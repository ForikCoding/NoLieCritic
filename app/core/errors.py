"""业务错误码与异常。

对应详细设计文档 5.3 错误码表。统一响应结构：{ code, message, data }。
成功 code=0，业务错误用自定义错误码，HTTP 状态码映射见 ERROR_HTTP_STATUS。
"""
from __future__ import annotations

# 错误码定义（成功为 0）
CODE_SUCCESS = 0
CODE_PARAM_ERROR = 40001              # 参数错误
CODE_LLM_ANALYSIS_REQUIRED = 40003    # 需要先进行 AI 语义分析
CODE_MERCHANT_NOT_FOUND = 40401       # 商家不存在
CODE_REPORT_NOT_FOUND = 40402         # 报告/笔记不存在
CODE_TASK_EXISTS = 40901              # 任务已存在/进行中
CODE_ANALYZE_FAILED = 50001           # 分析失败
CODE_GENERATE_FAILED = 50002          # 生成失败
CODE_LLM_KEYWORD_FAILED = 50003      # AI 关键词抽取失败（LLM 重试 3 次均未输出有效结构）
CODE_RATE_LIMITED = 42901             # 限流

# 错误码 → HTTP 状态码
ERROR_HTTP_STATUS: dict[int, int] = {
    CODE_PARAM_ERROR: 400,
    CODE_LLM_ANALYSIS_REQUIRED: 400,
    CODE_MERCHANT_NOT_FOUND: 404,
    CODE_REPORT_NOT_FOUND: 404,
    CODE_TASK_EXISTS: 409,
    CODE_ANALYZE_FAILED: 500,
    CODE_GENERATE_FAILED: 500,
    CODE_LLM_KEYWORD_FAILED: 500,
    CODE_RATE_LIMITED: 429,
}


class BusinessError(Exception):
    """业务异常：携带错误码与面向用户的消息。"""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    @property
    def http_status(self) -> int:
        return ERROR_HTTP_STATUS.get(self.code, 500)
