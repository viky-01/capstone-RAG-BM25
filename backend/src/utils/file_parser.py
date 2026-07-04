import io
import os
import tempfile

import docx
from fastapi import UploadFile
from llama_parse import LlamaParse


async def extract_text_from_file(file: UploadFile) -> str:
    """Extracts text from PDF, DOCX, or TXT files."""
    content = await file.read()
    filename = file.filename.lower()

    if filename.endswith(".pdf"):
        api_key = os.getenv("LLAMA_CLOUD_API_KEY")
        parser = LlamaParse(api_key=api_key, result_type="markdown")

        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        try:
            documents = await parser.aload_data(tmp_path)
            text = "\n\n".join([doc.text for doc in documents])
            return text.strip()
        finally:
            os.remove(tmp_path)

    elif filename.endswith(".docx"):
        doc = docx.Document(io.BytesIO(content))
        text = "\n".join([paragraph.text for paragraph in doc.paragraphs])
        return text.strip()

    elif filename.endswith(".txt"):
        return content.decode("utf-8")

    else:
        raise ValueError(
            f"Unsupported file format : {file.filename}. Please upload a .pdf, .docx, or .txt file."
        )
