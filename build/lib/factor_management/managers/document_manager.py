"""
Document Manager for the Factor Management System.

提供文档的业务逻辑操作，包括上传、查询、全文搜索等。
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import List, Optional

from factor_management.models.entities import Document
from factor_management.storage.database import DatabaseManager
from factor_management.storage.repositories import (
    DocumentRepository,
    BacktestRecordRepository,
)


class DocumentNotFoundError(Exception):
    """文档不存在错误"""
    pass


class BacktestRecordNotFoundError(Exception):
    """回测记录不存在错误"""
    pass


class UnsupportedFileTypeError(Exception):
    """不支持的文件类型错误"""
    pass


class FileStorageError(Exception):
    """文件存储错误"""
    pass


# Supported file types
SUPPORTED_FILE_TYPES = {
    "markdown": [".md", ".markdown"],
    "pdf": [".pdf"],
    "image": [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"],
}


def get_file_type(filename: str) -> Optional[str]:
    """
    根据文件名获取文件类型
    
    Args:
        filename: 文件名
        
    Returns:
        Optional[str]: 文件类型（markdown, pdf, image），不支持返回None
    """
    ext = Path(filename).suffix.lower()
    for file_type, extensions in SUPPORTED_FILE_TYPES.items():
        if ext in extensions:
            return file_type
    return None


class DocumentManager:
    """
    文档管理器
    
    实现IDocumentManager接口，提供文档的业务逻辑操作。
    
    Attributes:
        db: 数据库管理器
        doc_repo: 文档仓库
        record_repo: 回测记录仓库
        storage_path: 文件存储根路径
    """
    
    def __init__(
        self,
        db_manager: DatabaseManager,
        storage_path: Optional[str] = None,
    ):
        """
        初始化文档管理器
        
        Args:
            db_manager: 数据库管理器
            storage_path: 文件存储根路径（可选，默认为当前目录下的documents）
        """
        self.db = db_manager
        self.doc_repo = DocumentRepository(db_manager)
        self.record_repo = BacktestRecordRepository(db_manager)
        self.storage_path = storage_path or os.path.join(os.getcwd(), "documents")
    
    def upload_document(
        self,
        backtest_record_id: str,
        file_path: str,
        content: Optional[str] = None,
    ) -> Document:
        """
        上传文档
        
        Args:
            backtest_record_id: 回测记录ID
            file_path: 源文件路径
            content: Markdown内容（可选，用于全文搜索）
            
        Returns:
            Document: 创建的文档
            
        Raises:
            BacktestRecordNotFoundError: 回测记录不存在
            UnsupportedFileTypeError: 不支持的文件类型
            FileStorageError: 文件存储失败
        """
        # Validate backtest record exists
        if self.record_repo.get(backtest_record_id) is None:
            raise BacktestRecordNotFoundError(
                f"Backtest record with ID '{backtest_record_id}' not found"
            )
        
        # Get filename and validate file type
        filename = os.path.basename(file_path)
        file_type = get_file_type(filename)
        if file_type is None:
            raise UnsupportedFileTypeError(
                f"Unsupported file type for '{filename}'. "
                f"Supported types: {list(SUPPORTED_FILE_TYPES.keys())}"
            )
        
        # Read content for markdown files if not provided
        if file_type == "markdown" and content is None:
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
            except Exception as e:
                raise FileStorageError(f"Failed to read file: {e}")
        
        # Copy file to storage
        try:
            stored_path = self._store_file(backtest_record_id, file_path, filename)
        except Exception as e:
            raise FileStorageError(f"Failed to store file: {e}")
        
        # Create document entity
        document = Document(
            backtest_record_id=backtest_record_id,
            filename=filename,
            file_type=file_type,
            content=content,
            file_path=stored_path,
        )
        
        # Persist and return
        return self.doc_repo.create(document)
    
    def upload_document_from_content(
        self,
        backtest_record_id: str,
        filename: str,
        content: str,
        file_type: str = "markdown",
    ) -> Document:
        """
        从内容创建文档（不需要源文件）
        
        Args:
            backtest_record_id: 回测记录ID
            filename: 文件名
            content: 文档内容
            file_type: 文件类型
            
        Returns:
            Document: 创建的文档
            
        Raises:
            BacktestRecordNotFoundError: 回测记录不存在
            UnsupportedFileTypeError: 不支持的文件类型
            FileStorageError: 文件存储失败
        """
        # Validate backtest record exists
        if self.record_repo.get(backtest_record_id) is None:
            raise BacktestRecordNotFoundError(
                f"Backtest record with ID '{backtest_record_id}' not found"
            )
        
        # Validate file type
        if file_type not in SUPPORTED_FILE_TYPES:
            raise UnsupportedFileTypeError(
                f"Unsupported file type '{file_type}'. "
                f"Supported types: {list(SUPPORTED_FILE_TYPES.keys())}"
            )
        
        # Create storage directory
        storage_dir = os.path.join(self.storage_path, backtest_record_id)
        os.makedirs(storage_dir, exist_ok=True)
        
        # Write content to file
        stored_path = os.path.join(storage_dir, filename)
        try:
            with open(stored_path, "w", encoding="utf-8") as f:
                f.write(content)
        except Exception as e:
            raise FileStorageError(f"Failed to write file: {e}")
        
        # Create document entity
        document = Document(
            backtest_record_id=backtest_record_id,
            filename=filename,
            file_type=file_type,
            content=content if file_type == "markdown" else None,
            file_path=stored_path,
        )
        
        # Persist and return
        return self.doc_repo.create(document)
    
    def get_document(self, document_id: str) -> Optional[Document]:
        """
        获取文档
        
        Args:
            document_id: 文档ID
            
        Returns:
            Optional[Document]: 文档对象，不存在返回None
        """
        return self.doc_repo.get(document_id)
    
    def get_documents(self, backtest_record_id: str) -> List[Document]:
        """
        获取回测记录的所有文档
        
        Args:
            backtest_record_id: 回测记录ID
            
        Returns:
            List[Document]: 文档列表
        """
        return self.doc_repo.get_by_backtest_record(backtest_record_id)
    
    def search_documents(self, query: str) -> List[Document]:
        """
        全文搜索文档
        
        Args:
            query: 搜索关键词
            
        Returns:
            List[Document]: 匹配的文档列表
        """
        return self.doc_repo.search_fulltext(query)
    
    def delete_document(self, document_id: str) -> bool:
        """
        删除文档
        
        同时删除存储的文件。
        
        Args:
            document_id: 文档ID
            
        Returns:
            bool: 是否删除成功
            
        Raises:
            DocumentNotFoundError: 文档不存在
        """
        # Get document
        document = self.doc_repo.get(document_id)
        if document is None:
            raise DocumentNotFoundError(f"Document with ID '{document_id}' not found")
        
        # Delete file from storage
        try:
            if os.path.exists(document.file_path):
                os.remove(document.file_path)
        except Exception:
            pass  # Ignore file deletion errors
        
        # Delete from database
        return self.doc_repo.delete(document_id)
    
    def read_document_content(self, document_id: str) -> Optional[str]:
        """
        读取文档内容
        
        Args:
            document_id: 文档ID
            
        Returns:
            Optional[str]: 文档内容，不存在或无法读取返回None
            
        Raises:
            DocumentNotFoundError: 文档不存在
        """
        document = self.doc_repo.get(document_id)
        if document is None:
            raise DocumentNotFoundError(f"Document with ID '{document_id}' not found")
        
        # Return cached content if available
        if document.content:
            return document.content
        
        # Try to read from file
        try:
            with open(document.file_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            return None
    
    def _store_file(
        self,
        backtest_record_id: str,
        source_path: str,
        filename: str,
    ) -> str:
        """
        存储文件到指定目录
        
        Args:
            backtest_record_id: 回测记录ID
            source_path: 源文件路径
            filename: 文件名
            
        Returns:
            str: 存储后的文件路径
        """
        # Create storage directory
        storage_dir = os.path.join(self.storage_path, backtest_record_id)
        os.makedirs(storage_dir, exist_ok=True)
        
        # Copy file
        dest_path = os.path.join(storage_dir, filename)
        shutil.copy2(source_path, dest_path)
        
        return dest_path

