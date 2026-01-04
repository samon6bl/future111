"""
Task Manager for Playwright Automation MCP Server

任务流程管理模块，负责任务的创建、加载、保存、执行和历史记录。
支持步骤执行（条件分支、循环、重试）、参数替换和模板渲染。
"""

from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from playwright_mcp.database import DatabaseManager
from playwright_mcp.models import (
    ExecutionLog,
    ExecutionStatus,
    OutputConfig,
    StepType,
    Task,
    TaskOutputType,
    TaskResult,
    TaskStatus,
    TaskStep,
)
from playwright_mcp.output_transformer import TransformerRegistry


class TaskError(Exception):
    """任务相关错误基类"""
    pass


class TaskNotFoundError(TaskError):
    """任务未找到错误"""
    pass


class TaskStepError(TaskError):
    """任务步骤执行错误"""
    pass


class TaskParameterError(TaskError):
    """任务参数错误"""
    pass


class TaskExecutionError(TaskError):
    """任务执行错误"""
    pass


@dataclass
class StepExecutionContext:
    """步骤执行上下文"""
    task: Task
    parameters: Dict[str, Any]
    step_results: Dict[str, Any] = field(default_factory=dict)
    current_step_index: int = 0
    loop_counters: Dict[str, int] = field(default_factory=dict)
    extracted_data: Any = None


class ITaskManager(ABC):
    """任务管理器接口"""
    
    @abstractmethod
    async def create(
        self, 
        name: str, 
        description: str, 
        steps: List[TaskStep],
        parameters: Optional[Dict[str, Any]] = None,
        output_config: Optional[OutputConfig] = None
    ) -> Task:
        """创建新任务"""
        ...
    
    @abstractmethod
    async def load(self, task_id: Optional[str] = None, name: Optional[str] = None) -> Task:
        """加载任务（通过 ID 或名称）"""
        ...
    
    @abstractmethod
    async def save(self, task: Task) -> None:
        """保存任务"""
        ...
    
    @abstractmethod
    async def delete(self, task_id: str) -> bool:
        """删除任务"""
        ...
    
    @abstractmethod
    async def list_all(self, status: Optional[TaskStatus] = None) -> List[Task]:
        """列出所有任务"""
        ...
    
    @abstractmethod
    async def execute(
        self, 
        task_id: str, 
        parameters: Optional[Dict[str, Any]] = None,
        step_executor: Optional[Callable] = None
    ) -> TaskResult:
        """执行任务"""
        ...


class TaskManager(ITaskManager):
    """
    任务管理器实现
    
    负责任务的 CRUD 操作、执行和历史记录管理。
    """
    
    def __init__(self, db: DatabaseManager):
        """
        初始化任务管理器
        
        Args:
            db: 数据库管理器实例
        """
        self.db = db
        self.db.initialize()
    
    # ========================================================================
    # CRUD Operations
    # ========================================================================
    
    async def create(
        self, 
        name: str, 
        description: str, 
        steps: List[TaskStep],
        parameters: Optional[Dict[str, Any]] = None,
        output_config: Optional[OutputConfig] = None
    ) -> Task:
        """
        创建新任务
        
        Args:
            name: 任务名称（必须唯一）
            description: 任务描述
            steps: 任务步骤列表
            parameters: 任务参数定义
            output_config: 输出配置
            
        Returns:
            创建的任务对象
            
        Raises:
            TaskError: 任务名称已存在
        """
        # 检查名称是否已存在
        existing = self.db.fetch_one(
            "SELECT id FROM tasks WHERE name = ?",
            (name,)
        )
        if existing:
            raise TaskError(f"Task with name '{name}' already exists")
        
        task = Task(
            id=str(uuid.uuid4()),
            name=name,
            description=description,
            steps=steps,
            parameters=parameters or {},
            output_config=output_config or OutputConfig(),
            status=TaskStatus.DRAFT,
            version=1,
            created_at=time.time(),
            updated_at=time.time(),
        )
        
        await self.save(task)
        return task
    
    async def load(
        self, 
        task_id: Optional[str] = None, 
        name: Optional[str] = None
    ) -> Task:
        """
        加载任务
        
        Args:
            task_id: 任务 ID
            name: 任务名称
            
        Returns:
            任务对象
            
        Raises:
            TaskNotFoundError: 任务未找到
            ValueError: 必须提供 task_id 或 name
        """
        if not task_id and not name:
            raise ValueError("Must provide either task_id or name")
        
        if task_id:
            row = self.db.fetch_one(
                "SELECT * FROM tasks WHERE id = ?",
                (task_id,)
            )
        else:
            row = self.db.fetch_one(
                "SELECT * FROM tasks WHERE name = ?",
                (name,)
            )
        
        if not row:
            identifier = task_id or name
            raise TaskNotFoundError(f"Task not found: {identifier}")
        
        return self._row_to_task(row)
    
    async def save(self, task: Task) -> None:
        """
        保存任务到数据库
        
        Args:
            task: 任务对象
        """
        task.updated_at = time.time()
        
        # 检查是否存在
        existing = self.db.fetch_one(
            "SELECT id, version FROM tasks WHERE id = ?",
            (task.id,)
        )
        
        if existing:
            # 更新现有任务，版本号递增
            task.version = existing['version'] + 1
            self.db.execute(
                """
                UPDATE tasks SET
                    name = ?,
                    description = ?,
                    steps = ?,
                    parameters = ?,
                    output_config = ?,
                    status = ?,
                    version = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    task.name,
                    task.description,
                    json.dumps([s.to_dict() for s in task.steps], ensure_ascii=False),
                    json.dumps(task.parameters, ensure_ascii=False),
                    json.dumps(task.output_config.to_dict(), ensure_ascii=False),
                    task.status.value,
                    task.version,
                    task.updated_at,
                    task.id,
                )
            )
        else:
            # 插入新任务
            self.db.execute(
                """
                INSERT INTO tasks (
                    id, name, description, steps, parameters, 
                    output_config, status, version, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task.id,
                    task.name,
                    task.description,
                    json.dumps([s.to_dict() for s in task.steps], ensure_ascii=False),
                    json.dumps(task.parameters, ensure_ascii=False),
                    json.dumps(task.output_config.to_dict(), ensure_ascii=False),
                    task.status.value,
                    task.version,
                    task.created_at,
                    task.updated_at,
                )
            )
    
    async def delete(self, task_id: str) -> bool:
        """
        删除任务
        
        Args:
            task_id: 任务 ID
            
        Returns:
            是否成功删除
        """
        # 检查任务是否存在
        existing = self.db.fetch_one(
            "SELECT id FROM tasks WHERE id = ?",
            (task_id,)
        )
        
        if not existing:
            return False
        
        # 删除相关的执行日志
        self.db.execute(
            "DELETE FROM execution_logs WHERE task_id = ?",
            (task_id,)
        )
        
        # 删除相关的任务结果
        self.db.execute(
            "DELETE FROM task_results WHERE task_id = ?",
            (task_id,)
        )
        
        # 删除任务
        self.db.execute(
            "DELETE FROM tasks WHERE id = ?",
            (task_id,)
        )
        
        return True
    
    async def list_all(self, status: Optional[TaskStatus] = None) -> List[Task]:
        """
        列出所有任务
        
        Args:
            status: 可选的状态过滤
            
        Returns:
            任务列表
        """
        if status:
            rows = self.db.fetch_all(
                "SELECT * FROM tasks WHERE status = ? ORDER BY updated_at DESC",
                (status.value,)
            )
        else:
            rows = self.db.fetch_all(
                "SELECT * FROM tasks ORDER BY updated_at DESC"
            )
        
        return [self._row_to_task(row) for row in rows]

    
    # ========================================================================
    # Task Execution
    # ========================================================================
    
    async def execute(
        self, 
        task_id: str, 
        parameters: Optional[Dict[str, Any]] = None,
        step_executor: Optional[Callable] = None
    ) -> TaskResult:
        """
        执行任务
        
        Args:
            task_id: 任务 ID
            parameters: 运行时参数（覆盖任务默认参数）
            step_executor: 步骤执行器（用于实际执行自动化操作）
            
        Returns:
            任务执行结果
        """
        start_time = time.time()
        execution_id = str(uuid.uuid4())
        
        try:
            # 加载任务
            task = await self.load(task_id=task_id)
            
            # 合并参数
            merged_params = {**task.parameters, **(parameters or {})}
            
            # 创建执行上下文
            context = StepExecutionContext(
                task=task,
                parameters=merged_params,
            )
            
            # 执行所有步骤
            await self._execute_steps(context, step_executor, execution_id)
            
            # 获取原始数据
            raw_data = context.extracted_data or context.step_results
            
            # 转换输出格式
            formatted_output = TransformerRegistry.transform(
                raw_data, 
                task.output_config
            )
            
            execution_time_ms = (time.time() - start_time) * 1000
            
            # 保存任务结果
            await self._save_task_result(
                task_id=task_id,
                execution_id=execution_id,
                output_type=task.output_config.type,
                raw_data=raw_data,
                formatted_output=formatted_output,
                execution_time_ms=execution_time_ms,
            )
            
            return TaskResult(
                task_id=task_id,
                success=True,
                raw_data=raw_data,
                formatted_output=formatted_output,
                output_type=task.output_config.type,
                step_results=context.step_results,
                metadata={
                    "execution_id": execution_id,
                    "parameters": merged_params,
                },
                execution_time_ms=execution_time_ms,
            )
            
        except Exception as e:
            execution_time_ms = (time.time() - start_time) * 1000
            
            # 记录错误日志
            await self._log_execution(
                execution_id=str(uuid.uuid4()),
                task_id=task_id,
                step_id="",
                status=ExecutionStatus.FAILED,
                started_at=start_time,
                finished_at=time.time(),
                error=str(e),
            )
            
            return TaskResult(
                task_id=task_id,
                success=False,
                raw_data=None,
                formatted_output=None,
                output_type=TaskOutputType.RAW,
                execution_time_ms=execution_time_ms,
                error=str(e),
            )
    
    async def _execute_steps(
        self, 
        context: StepExecutionContext,
        step_executor: Optional[Callable],
        execution_id: str
    ) -> None:
        """
        执行任务步骤
        
        Args:
            context: 执行上下文
            step_executor: 步骤执行器
            execution_id: 执行 ID
        """
        steps = context.task.steps
        step_map = {step.id: step for step in steps}
        
        current_index = 0
        visited_steps = set()  # 防止无限循环
        max_iterations = len(steps) * 100  # 最大迭代次数
        iteration_count = 0
        
        while current_index < len(steps) and iteration_count < max_iterations:
            iteration_count += 1
            step = steps[current_index]
            
            # 检查条件
            if step.condition:
                condition_result = self._evaluate_condition(
                    step.condition, 
                    context
                )
                if not condition_result:
                    # 条件不满足，跳过此步骤
                    current_index += 1
                    continue
            
            # 执行步骤（带重试）
            step_result = await self._execute_step_with_retry(
                step=step,
                context=context,
                step_executor=step_executor,
                execution_id=execution_id,
            )
            
            # 存储步骤结果
            if step.output_key:
                context.step_results[step.output_key] = step_result
            else:
                context.step_results[step.id] = step_result
            
            # 处理提取数据
            if step.type == StepType.EXTRACT and step_result.get("success"):
                context.extracted_data = step_result.get("data")
            
            # 确定下一步
            if step_result.get("success", True):
                if step.on_success and step.on_success in step_map:
                    # 跳转到指定步骤
                    next_step = step_map[step.on_success]
                    current_index = steps.index(next_step)
                else:
                    current_index += 1
            else:
                if step.on_failure and step.on_failure in step_map:
                    # 跳转到失败处理步骤
                    next_step = step_map[step.on_failure]
                    current_index = steps.index(next_step)
                else:
                    # 步骤失败且无失败处理，抛出异常
                    raise TaskStepError(
                        f"Step '{step.name}' failed: {step_result.get('error', 'Unknown error')}"
                    )
    
    async def _execute_step_with_retry(
        self,
        step: TaskStep,
        context: StepExecutionContext,
        step_executor: Optional[Callable],
        execution_id: str,
    ) -> Dict[str, Any]:
        """
        执行步骤（带重试机制）
        
        Args:
            step: 任务步骤
            context: 执行上下文
            step_executor: 步骤执行器
            execution_id: 执行 ID
            
        Returns:
            步骤执行结果
        """
        last_error = None
        
        for attempt in range(step.retry_count + 1):
            started_at = time.time()
            
            try:
                # 参数替换
                processed_step = self._substitute_parameters(step, context)
                
                # 执行步骤
                result = await self._execute_single_step(
                    processed_step, 
                    context, 
                    step_executor
                )
                
                # 记录成功日志
                await self._log_execution(
                    execution_id=f"{execution_id}_{step.id}_{attempt}",
                    task_id=context.task.id,
                    step_id=step.id,
                    status=ExecutionStatus.SUCCESS,
                    started_at=started_at,
                    finished_at=time.time(),
                    result=result,
                )
                
                return result
                
            except Exception as e:
                last_error = e
                
                # 记录失败日志
                await self._log_execution(
                    execution_id=f"{execution_id}_{step.id}_{attempt}",
                    task_id=context.task.id,
                    step_id=step.id,
                    status=ExecutionStatus.FAILED,
                    started_at=started_at,
                    finished_at=time.time(),
                    error=str(e),
                )
                
                # 如果还有重试机会，等待后重试
                if attempt < step.retry_count:
                    await asyncio.sleep(step.retry_delay / 1000.0)
        
        # 所有重试都失败
        return {
            "success": False,
            "error": str(last_error) if last_error else "Unknown error",
        }
    
    async def _execute_single_step(
        self,
        step: TaskStep,
        context: StepExecutionContext,
        step_executor: Optional[Callable],
    ) -> Dict[str, Any]:
        """
        执行单个步骤
        
        Args:
            step: 任务步骤
            context: 执行上下文
            step_executor: 步骤执行器
            
        Returns:
            步骤执行结果
        """
        # 如果提供了步骤执行器，使用它
        if step_executor:
            return await step_executor(step, context)
        
        # 默认实现：返回模拟结果
        # 实际使用时应该集成 AutomationEngine
        return {
            "success": True,
            "step_type": step.type.value,
            "step_name": step.name,
            "selector": step.selector,
            "value": step.value,
        }

    
    # ========================================================================
    # Parameter Substitution and Template Rendering
    # ========================================================================
    
    def _substitute_parameters(
        self, 
        step: TaskStep, 
        context: StepExecutionContext
    ) -> TaskStep:
        """
        替换步骤中的参数占位符
        
        支持的占位符格式：
        - {{param_name}}: 从参数中获取值
        - {{step.step_id.field}}: 从步骤结果中获取值
        
        Args:
            step: 原始步骤
            context: 执行上下文
            
        Returns:
            参数替换后的步骤
        """
        # 创建步骤副本
        step_dict = step.to_dict()
        
        # 需要替换的字段
        fields_to_substitute = ['selector', 'nlp_description', 'value', 'condition']
        
        for field in fields_to_substitute:
            if step_dict.get(field):
                step_dict[field] = self._substitute_string(
                    step_dict[field], 
                    context
                )
        
        return TaskStep.from_dict(step_dict)
    
    def _substitute_string(
        self, 
        template: str, 
        context: StepExecutionContext
    ) -> str:
        """
        替换字符串中的占位符
        
        Args:
            template: 包含占位符的字符串
            context: 执行上下文
            
        Returns:
            替换后的字符串
        """
        if not template:
            return template
        
        # 匹配 {{...}} 格式的占位符
        pattern = r'\{\{([^}]+)\}\}'
        
        def replace_match(match):
            placeholder = match.group(1).strip()
            
            # 尝试从步骤结果获取（格式：step.step_id.field）
            if placeholder.startswith('step.'):
                parts = placeholder.split('.', 2)
                if len(parts) >= 2:
                    step_id = parts[1]
                    field = parts[2] if len(parts) > 2 else None
                    
                    step_result = context.step_results.get(step_id)
                    if step_result:
                        if field:
                            value = step_result.get(field, match.group(0))
                        else:
                            value = step_result
                        return str(value) if not isinstance(value, str) else value
            
            # 尝试从参数获取
            if placeholder in context.parameters:
                value = context.parameters[placeholder]
                return str(value) if not isinstance(value, str) else value
            
            # 未找到，返回原始占位符
            return match.group(0)
        
        return re.sub(pattern, replace_match, template)
    
    def _evaluate_condition(
        self, 
        condition: str, 
        context: StepExecutionContext
    ) -> bool:
        """
        评估条件表达式
        
        支持的条件格式：
        - {{param}} == "value"
        - {{step.step_id.field}} != ""
        - {{param}} > 0
        
        Args:
            condition: 条件表达式
            context: 执行上下文
            
        Returns:
            条件是否满足
        """
        if not condition:
            return True
        
        # 先替换占位符
        substituted = self._substitute_string(condition, context)
        
        # 简单的条件评估
        try:
            # 安全评估：只允许比较操作
            # 支持 ==, !=, >, <, >=, <=, in, not in
            
            # 处理字符串比较
            if '==' in substituted:
                parts = substituted.split('==', 1)
                left = parts[0].strip().strip('"\'')
                right = parts[1].strip().strip('"\'')
                return left == right
            
            if '!=' in substituted:
                parts = substituted.split('!=', 1)
                left = parts[0].strip().strip('"\'')
                right = parts[1].strip().strip('"\'')
                return left != right
            
            if '>=' in substituted:
                parts = substituted.split('>=', 1)
                left = float(parts[0].strip())
                right = float(parts[1].strip())
                return left >= right
            
            if '<=' in substituted:
                parts = substituted.split('<=', 1)
                left = float(parts[0].strip())
                right = float(parts[1].strip())
                return left <= right
            
            if '>' in substituted:
                parts = substituted.split('>', 1)
                left = float(parts[0].strip())
                right = float(parts[1].strip())
                return left > right
            
            if '<' in substituted:
                parts = substituted.split('<', 1)
                left = float(parts[0].strip())
                right = float(parts[1].strip())
                return left < right
            
            # 布尔值
            if substituted.lower() in ('true', '1', 'yes'):
                return True
            if substituted.lower() in ('false', '0', 'no', ''):
                return False
            
            # 默认：非空字符串为真
            return bool(substituted.strip())
            
        except Exception:
            # 评估失败，默认为假
            return False
    
    # ========================================================================
    # Execution History and Logging
    # ========================================================================
    
    async def _log_execution(
        self,
        execution_id: str,
        task_id: str,
        step_id: str,
        status: ExecutionStatus,
        started_at: float,
        finished_at: Optional[float] = None,
        result: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        screenshot: Optional[str] = None,
    ) -> None:
        """
        记录执行日志
        
        Args:
            execution_id: 执行 ID
            task_id: 任务 ID
            step_id: 步骤 ID
            status: 执行状态
            started_at: 开始时间
            finished_at: 结束时间
            result: 执行结果
            error: 错误信息
            screenshot: 截图路径
        """
        self.db.execute(
            """
            INSERT INTO execution_logs (
                id, task_id, step_id, status, started_at, 
                finished_at, result, error, screenshot_path
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                execution_id,
                task_id,
                step_id,
                status.value,
                started_at,
                finished_at,
                json.dumps(result, ensure_ascii=False) if result else None,
                error,
                screenshot,
            )
        )
    
    async def _save_task_result(
        self,
        task_id: str,
        execution_id: str,
        output_type: TaskOutputType,
        raw_data: Any,
        formatted_output: Any,
        execution_time_ms: float,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        保存任务执行结果
        
        Args:
            task_id: 任务 ID
            execution_id: 执行 ID
            output_type: 输出类型
            raw_data: 原始数据
            formatted_output: 格式化输出
            execution_time_ms: 执行时间（毫秒）
            metadata: 元数据
        """
        # 获取内容类型
        transformer = TransformerRegistry.get(output_type)
        content_type = transformer.get_content_type()
        
        # 序列化输出
        if isinstance(formatted_output, str):
            formatted_str = formatted_output
        else:
            formatted_str = json.dumps(formatted_output, ensure_ascii=False)
        
        self.db.execute(
            """
            INSERT INTO task_results (
                id, task_id, execution_id, output_type, raw_data,
                formatted_output, content_type, metadata, execution_time_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                task_id,
                execution_id,
                output_type.value,
                json.dumps(raw_data, ensure_ascii=False) if raw_data else None,
                formatted_str,
                content_type,
                json.dumps(metadata, ensure_ascii=False) if metadata else None,
                execution_time_ms,
                time.time(),
            )
        )
    
    async def get_execution_history(
        self, 
        task_id: str,
        limit: int = 100
    ) -> List[ExecutionLog]:
        """
        获取任务执行历史
        
        Args:
            task_id: 任务 ID
            limit: 返回记录数限制
            
        Returns:
            执行日志列表
        """
        rows = self.db.fetch_all(
            """
            SELECT * FROM execution_logs 
            WHERE task_id = ? 
            ORDER BY started_at DESC 
            LIMIT ?
            """,
            (task_id, limit)
        )
        
        return [self._row_to_execution_log(row) for row in rows]
    
    async def get_task_results(
        self,
        task_id: str,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        获取任务执行结果
        
        Args:
            task_id: 任务 ID
            limit: 返回记录数限制
            
        Returns:
            任务结果列表
        """
        rows = self.db.fetch_all(
            """
            SELECT * FROM task_results 
            WHERE task_id = ? 
            ORDER BY created_at DESC 
            LIMIT ?
            """,
            (task_id, limit)
        )
        
        results = []
        for row in rows:
            results.append({
                "id": row["id"],
                "task_id": row["task_id"],
                "execution_id": row["execution_id"],
                "output_type": row["output_type"],
                "raw_data": json.loads(row["raw_data"]) if row["raw_data"] else None,
                "formatted_output": row["formatted_output"],
                "content_type": row["content_type"],
                "metadata": json.loads(row["metadata"]) if row["metadata"] else None,
                "execution_time_ms": row["execution_time_ms"],
                "created_at": row["created_at"],
            })
        
        return results

    
    # ========================================================================
    # Import/Export
    # ========================================================================
    
    async def export_task(self, task_id: str) -> str:
        """
        导出任务为 JSON 字符串
        
        Args:
            task_id: 任务 ID
            
        Returns:
            JSON 字符串
        """
        task = await self.load(task_id=task_id)
        return task.to_json()
    
    async def import_task(
        self, 
        json_str: str,
        new_name: Optional[str] = None
    ) -> Task:
        """
        从 JSON 字符串导入任务
        
        Args:
            json_str: JSON 字符串
            new_name: 新任务名称（可选，用于避免名称冲突）
            
        Returns:
            导入的任务对象
        """
        task_data = json.loads(json_str)
        
        # 生成新 ID
        task_data["id"] = str(uuid.uuid4())
        
        # 使用新名称或添加后缀避免冲突
        if new_name:
            task_data["name"] = new_name
        else:
            # 检查名称是否存在，如果存在则添加后缀
            base_name = task_data["name"]
            counter = 1
            while True:
                existing = self.db.fetch_one(
                    "SELECT id FROM tasks WHERE name = ?",
                    (task_data["name"],)
                )
                if not existing:
                    break
                task_data["name"] = f"{base_name}_{counter}"
                counter += 1
        
        # 重置时间戳和版本
        task_data["created_at"] = time.time()
        task_data["updated_at"] = time.time()
        task_data["version"] = 1
        task_data["status"] = TaskStatus.DRAFT.value
        
        task = Task.from_dict(task_data)
        await self.save(task)
        
        return task
    
    # ========================================================================
    # Helper Methods
    # ========================================================================
    
    def _row_to_task(self, row) -> Task:
        """
        将数据库行转换为 Task 对象
        
        Args:
            row: 数据库行
            
        Returns:
            Task 对象
        """
        steps_data = json.loads(row["steps"])
        steps = [TaskStep.from_dict(s) for s in steps_data]
        
        parameters = json.loads(row["parameters"]) if row["parameters"] else {}
        output_config_data = json.loads(row["output_config"]) if row["output_config"] else {}
        
        return Task(
            id=row["id"],
            name=row["name"],
            description=row["description"] or "",
            steps=steps,
            parameters=parameters,
            output_config=OutputConfig.from_dict(output_config_data),
            status=TaskStatus(row["status"]),
            version=row["version"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
    
    def _row_to_execution_log(self, row) -> ExecutionLog:
        """
        将数据库行转换为 ExecutionLog 对象
        
        Args:
            row: 数据库行
            
        Returns:
            ExecutionLog 对象
        """
        return ExecutionLog(
            id=row["id"],
            task_id=row["task_id"],
            step_id=row["step_id"] or "",
            status=ExecutionStatus(row["status"]),
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            result=json.loads(row["result"]) if row["result"] else None,
            error=row["error"],
            screenshot=row["screenshot_path"],
        )
    
    # ========================================================================
    # Task Status Management
    # ========================================================================
    
    async def activate(self, task_id: str) -> Task:
        """
        激活任务（将状态设为 ACTIVE）
        
        Args:
            task_id: 任务 ID
            
        Returns:
            更新后的任务
        """
        task = await self.load(task_id=task_id)
        task.status = TaskStatus.ACTIVE
        await self.save(task)
        return task
    
    async def archive(self, task_id: str) -> Task:
        """
        归档任务（将状态设为 ARCHIVED）
        
        Args:
            task_id: 任务 ID
            
        Returns:
            更新后的任务
        """
        task = await self.load(task_id=task_id)
        task.status = TaskStatus.ARCHIVED
        await self.save(task)
        return task
    
    async def update_task(
        self,
        task_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        steps: Optional[List[TaskStep]] = None,
        parameters: Optional[Dict[str, Any]] = None,
        output_config: Optional[OutputConfig] = None,
    ) -> Task:
        """
        更新任务
        
        Args:
            task_id: 任务 ID
            name: 新名称
            description: 新描述
            steps: 新步骤列表
            parameters: 新参数
            output_config: 新输出配置
            
        Returns:
            更新后的任务
        """
        task = await self.load(task_id=task_id)
        
        if name is not None:
            # 检查新名称是否与其他任务冲突
            existing = self.db.fetch_one(
                "SELECT id FROM tasks WHERE name = ? AND id != ?",
                (name, task_id)
            )
            if existing:
                raise TaskError(f"Task with name '{name}' already exists")
            task.name = name
        
        if description is not None:
            task.description = description
        
        if steps is not None:
            task.steps = steps
        
        if parameters is not None:
            task.parameters = parameters
        
        if output_config is not None:
            task.output_config = output_config
        
        await self.save(task)
        return task


# ============================================================================
# Factory Function
# ============================================================================

def create_task_manager(db_path: str = "automation.db") -> TaskManager:
    """
    创建任务管理器实例
    
    Args:
        db_path: 数据库文件路径
        
    Returns:
        TaskManager 实例
    """
    db = DatabaseManager(db_path)
    return TaskManager(db)
