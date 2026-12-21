from pydantic import BaseModel


class MultiplyArgs(BaseModel):
    a: float
    b: float


class ReadFileArgs(BaseModel):
    path: str


class ListDirectoryArgs(BaseModel):
    path: str = "."


class WriteFileArgs(ReadFileArgs):
    content: str
