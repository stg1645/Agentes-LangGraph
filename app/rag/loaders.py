import io
import polars as pl
from pypdf import PdfReader
from docx import Document

def extract_text_from_file(file_bytes: bytes, filename: str) -> str:
    """
    Detecta la extensión y extrae el texto plano usando Polars para Excel.
    """
    ext = filename.split('.')[-1].lower()
    
    try:
        if ext == 'pdf':
            reader = PdfReader(io.BytesIO(file_bytes))
            text = "\n".join([page.extract_text() for page in reader.pages if page.extract_text()])
            return text
            
        elif ext in ['docx', 'doc']:
            doc = Document(io.BytesIO(file_bytes))
            text = "\n".join([para.text for para in doc.paragraphs if para.text.strip()])
            return text
            
        elif ext in ['xlsx', 'xls']:
            # LÓGICA POLARS 🐻‍❄️
            # Leemos el Excel desde la memoria (BytesIO)
            # engine='fastexcel' es el más rápido actualmente
            df = pl.read_excel(io.BytesIO(file_bytes), engine='fastexcel')
            
            # Convertimos a CSV string para que el LLM lo entienda bien (es más token-efficient que JSON)
            # separator='\t' (tabulador) suele confundir menos al LLM que las comas en textos financieros
            return df.write_csv(separator="\t")
            
        elif ext == 'txt':
            return file_bytes.decode('utf-8')
            
        else:
            raise ValueError(f"Formato no soportado: {ext}")
            
    except Exception as e:
        raise ValueError(f"Error procesando archivo {filename}: {str(e)}")
