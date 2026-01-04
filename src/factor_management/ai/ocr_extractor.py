"""
OCR Extractor for the Factor Management System.

使用DeepSeek OCR API将图片和PDF转换为Markdown格式。
支持OpenAI兼容的API格式。
"""

from __future__ import annotations

import base64
import os
from typing import List, Optional, Protocol

import httpx

from factor_management.models.extraction import OCRConfig


class OCRAPIError(Exception):
    """OCR API调用失败异常"""
    pass


class IOCRExtractor(Protocol):
    """OCR提取器接口"""
    
    def extract_from_image(self, image_path: str) -> str:
        """从图片提取Markdown"""
        ...
    
    def extract_from_pdf(self, pdf_path: str) -> str:
        """从PDF提取Markdown"""
        ...


class OCRExtractor:
    """
    OCR提取器实现
    
    使用DeepSeek Vision API将图片和PDF转换为Markdown格式。
    支持OpenAI兼容的API格式。
    """
    
    # 支持的图片格式
    SUPPORTED_IMAGE_FORMATS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'}
    
    def __init__(self, config: Optional[OCRConfig] = None):
        """
        初始化OCR提取器
        
        Args:
            config: OCR配置，如果为None则使用默认配置
        """
        self.config = config or OCRConfig()

    def _encode_image_to_base64(self, image_path: str) -> str:
        """
        将图片编码为base64字符串
        
        Args:
            image_path: 图片文件路径
            
        Returns:
            str: base64编码的图片数据
            
        Raises:
            FileNotFoundError: 图片文件不存在
            OCRAPIError: 不支持的图片格式
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image file not found: {image_path}")
        
        ext = os.path.splitext(image_path)[1].lower()
        if ext not in self.SUPPORTED_IMAGE_FORMATS:
            raise OCRAPIError(f"Unsupported image format: {ext}")
        
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")
    
    def _get_image_media_type(self, image_path: str) -> str:
        """
        获取图片的MIME类型
        
        Args:
            image_path: 图片文件路径
            
        Returns:
            str: MIME类型
        """
        ext = os.path.splitext(image_path)[1].lower()
        media_types = {
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.gif': 'image/gif',
            '.webp': 'image/webp',
            '.bmp': 'image/bmp',
        }
        return media_types.get(ext, 'image/png')
    
    def _call_api(self, image_data: str, media_type: str) -> str:
        """
        调用DeepSeek Vision API
        
        Args:
            image_data: base64编码的图片数据
            media_type: 图片MIME类型
            
        Returns:
            str: 提取的Markdown内容
            
        Raises:
            OCRAPIError: API调用失败
        """
        if not self.config.api_key:
            raise OCRAPIError("API key is not configured")
        
        url = f"{self.config.api_base}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

        # 构建OpenAI兼容的请求体
        payload = {
            "model": self.config.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an OCR assistant. Extract all text content from the image "
                        "and convert it to well-formatted Markdown. Preserve the original "
                        "structure including tables, formulas, and formatting. "
                        "For mathematical formulas, use LaTeX notation. "
                        "For tables, use Markdown table syntax."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{media_type};base64,{image_data}",
                            },
                        },
                        {
                            "type": "text",
                            "text": "Please extract all text from this image and convert to Markdown format.",
                        },
                    ],
                },
            ],
            "max_tokens": 4096,
            "temperature": 0.1,
        }
        
        try:
            with httpx.Client(timeout=self.config.timeout) as client:
                response = client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                
                result = response.json()
                if "choices" not in result or len(result["choices"]) == 0:
                    raise OCRAPIError("Invalid API response: no choices returned")
                
                return result["choices"][0]["message"]["content"]
        except httpx.HTTPStatusError as e:
            raise OCRAPIError(f"API request failed with status {e.response.status_code}: {e.response.text}")
        except httpx.RequestError as e:
            raise OCRAPIError(f"API request failed: {str(e)}")
        except (KeyError, IndexError) as e:
            raise OCRAPIError(f"Invalid API response format: {str(e)}")

    def extract_from_image(self, image_path: str) -> str:
        """
        从图片提取Markdown内容
        
        Args:
            image_path: 图片文件路径
            
        Returns:
            str: 提取的Markdown内容
            
        Raises:
            FileNotFoundError: 图片文件不存在
            OCRAPIError: API调用失败或不支持的格式
        """
        image_data = self._encode_image_to_base64(image_path)
        media_type = self._get_image_media_type(image_path)
        return self._call_api(image_data, media_type)
    
    def extract_from_pdf(self, pdf_path: str) -> str:
        """
        从PDF提取Markdown内容
        
        将PDF每页转换为图片，然后逐页提取文本，最后合并结果。
        
        Args:
            pdf_path: PDF文件路径
            
        Returns:
            str: 提取的Markdown内容，多页之间用分隔符分开
            
        Raises:
            FileNotFoundError: PDF文件不存在
            OCRAPIError: API调用失败或PDF处理失败
        """
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")
        
        try:
            # 尝试导入pdf2image
            from pdf2image import convert_from_path
        except ImportError:
            raise OCRAPIError(
                "pdf2image is required for PDF processing. "
                "Install it with: pip install pdf2image"
            )
        
        try:
            # 将PDF转换为图片列表
            images = convert_from_path(pdf_path)
        except Exception as e:
            raise OCRAPIError(f"Failed to convert PDF to images: {str(e)}")
        
        if not images:
            raise OCRAPIError("PDF contains no pages")
        
        # 逐页提取文本
        page_contents: List[str] = []
        for i, image in enumerate(images, start=1):
            # 将PIL Image转换为base64
            import io
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            image_data = base64.b64encode(buffer.getvalue()).decode("utf-8")
            
            # 调用API提取文本
            content = self._call_api(image_data, "image/png")
            page_contents.append(content)
        
        # 合并多页内容，使用分隔符
        if len(page_contents) == 1:
            return page_contents[0]
        
        result_parts = []
        for i, content in enumerate(page_contents, start=1):
            result_parts.append(f"<!-- Page {i} -->\n\n{content}")
        
        return "\n\n---\n\n".join(result_parts)
