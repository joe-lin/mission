"""Mission 内置工作流定义集中注册目录。"""

from .code_delivery import CODE_DELIVERY_ID, code_delivery_workflow
from .default import DEFAULT_ID, default_workflow
from .default_task import DEFAULT_TASK_ID, default_task_workflow
from .picture_book import PICTURE_BOOK_ID, picture_book_workflow
from .stock_investment import STOCK_INVESTMENT_ID, stock_investment_workflow
from .wechat_article import WECHAT_ARTICLE_ID, wechat_article_workflow

__all__ = [
    "DEFAULT_ID", "default_workflow",
    "DEFAULT_TASK_ID", "default_task_workflow",
    "STOCK_INVESTMENT_ID", "stock_investment_workflow",
    "CODE_DELIVERY_ID", "code_delivery_workflow",
    "PICTURE_BOOK_ID", "picture_book_workflow",
    "WECHAT_ARTICLE_ID", "wechat_article_workflow",
]
