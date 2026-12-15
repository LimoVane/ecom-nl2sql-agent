"""
SQL 示例业务实体
"""
from pydantic import BaseModel


class SQLExample(BaseModel):
    id: str
    question: str
    sql: str
    category: str
    verified: bool