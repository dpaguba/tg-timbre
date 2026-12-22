from typing import Literal

FileFormat = Literal["txt", "md", "docx"]
FILE_FORMATS: tuple[FileFormat, ...] = ("txt", "md", "docx")
