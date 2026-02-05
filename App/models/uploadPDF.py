import os
import hashlib
import traceback
import asyncio
import aiofiles
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Any, Optional
from datetime import datetime
import re
import fitz  # PyMuPDF
import numpy as np
import chromadb
from chromadb.utils import embedding_functions
from fastapi import UploadFile, HTTPException
from App.core.settings import settings

# Thread pool for CPU-intensive operations (using ThreadPoolExecutor for PyMuPDF compatibility)
_pdf_process_pool = ThreadPoolExecutor(max_workers=4)


class PDFDatasheetUploadService:
    """
    Async service class for uploading and processing PDF datasheets to existing ChromaDB
    """
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
            
        self.chroma_db_path = settings.CHROMADB_PATH
        self.collection_name = settings.COLLECTION_NAME
        self.embedding_model = settings.HUGGINGFACE_MODEL
        self.temp_upload_dir = settings.PDF_DIR
        
        # Ensure directories exist
        os.makedirs(self.temp_upload_dir, exist_ok=True)
        os.makedirs(os.path.dirname(self.chroma_db_path), exist_ok=True)
        
        # Initialize ChromaDB client
        self.chroma_client = None
        self.collection = None
        self._initialize_chromadb()
        
        # Patterns for datasheet processing
        self._initialize_patterns()
        
        print(f"✅ PDF Datasheet Upload Service initialized")
        print(f"   ChromaDB Path: {self.chroma_db_path}")
        print(f"   Collection: {self.collection_name}")
        print(f"   Embedding Model: {self.embedding_model}")
        
        self._initialized = True
    
    def _initialize_chromadb(self):
        """Initialize ChromaDB connection"""
        try:
            self.chroma_client = chromadb.PersistentClient(path=self.chroma_db_path)
            
            # Use the same embedding function
            self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name=self.embedding_model,
                normalize_embeddings=True,
                device="cpu"
            )
            
            # Get or create collection
            try:
                self.collection = self.chroma_client.get_collection(
                    name=self.collection_name,
                    embedding_function=self.embedding_fn
                )
                print(f"📂 Using existing collection: {self.collection_name}")
            except:
                # Create new collection
                collection_metadata = {
                    "hnsw:space": "cosine",
                    "created": datetime.now().isoformat(),
                    "model": self.embedding_model,
                    "purpose": "unified_datasheet_vector_store"
                }
                
                self.collection = self.chroma_client.create_collection(
                    name=self.collection_name,
                    embedding_function=self.embedding_fn,
                    metadata=collection_metadata
                )
                print(f"📁 Created new collection: {self.collection_name}")
            
            print(f"📊 Documents in collection: {self.collection.count()}")
            
        except Exception as e:
            raise Exception(f"Failed to initialize ChromaDB: {str(e)}")
    
    def _initialize_patterns(self):
        """Initialize regex patterns for datasheet processing"""
        self.patterns = {
            'table': re.compile(r'Table\s+\d+[.:]?\s*(.*?)(?=\n|$)', re.IGNORECASE | re.DOTALL),
            'figure': re.compile(r'Fig(?:ure)?\.?\s*\d+[.:]?\s*(.*?)(?=\n|$)', re.IGNORECASE),
            'register': re.compile(r'Register\s+(\w+)|Addr(?:ess)?\s*[=:]\s*([0-9A-Fx]+)', re.IGNORECASE),
            'pin': re.compile(r'\b(DIN|DOUT|CLK|CLOCK|SCLK|SCK|MOSI|MISO|CS|SS|LOAD|LATCH'
                            r'|VCC|VDD|VSS|GND|AGND|DGND|AVCC|DVCC'
                            r'|RESET|RST|INT|IRQ|RX|TX|SDA|SCL'
                            r'|A[0-9]+|D[0-9]+|AD[0-9]+|P[0-9]+\.[0-9]+)\b', re.IGNORECASE),
            'parameter': re.compile(r'([A-Z][A-Za-z0-9_+\-]+)\s*[=:]\s*([0-9.+\-eE]+)\s*([a-zA-ZµΩkMmµ]*)|'
                                  r'([A-Z][A-Za-z0-9_+\-]+)\s+([0-9.+\-eE]+)\s*([a-zA-ZµΩkMmµ]*)'),
            'heading': re.compile(r'^(\d+(\.\d+)*[\.\s]+.+)$|^([A-Z][A-Z\s]{3,})$|'
                                r'^(ABSTRACT|INTRODUCTION|FEATURES|DESCRIPTION|'
                                'PIN CONFIGURATION|ELECTRICAL CHARACTERISTICS|'
                                'TIMING CHARACTERISTICS|APPLICATIONS|'
                                'TYPICAL APPLICATION|REFERENCE DESIGN)'),
            'note': re.compile(r'NOTE\s*[.:]|Note\s*[.:]', re.IGNORECASE),
            'warning': re.compile(r'WARNING\s*[.:]|CAUTION\s*[.:]', re.IGNORECASE)
        }
    
    async def upload_and_process_pdf(
        self,
        upload_file: UploadFile,
        user_id: Optional[str] = None,
        tags: Optional[List[str]] = None,
        additional_metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Async method to upload and process a PDF datasheet
        
        Args:
            upload_file: FastAPI UploadFile object
            user_id: Optional user ID for tracking
            tags: Optional list of tags
            additional_metadata: Optional additional metadata
        
        Returns:
            Dictionary with processing results
        """
        start_time = datetime.now()
        
        # Validate file
        if not upload_file.filename.lower().endswith('.pdf'):
            raise HTTPException(
                status_code=400,
                detail="Only PDF files are supported"
            )
        
        # Generate unique temp filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_hash = hashlib.md5(upload_file.filename.encode()).hexdigest()[:8]
        temp_filename = f"{timestamp}_{file_hash}_{upload_file.filename}"
        temp_filepath = os.path.join(self.temp_upload_dir, temp_filename)
        
        try:
            # Step 1: Save uploaded file asynchronously
            print(f"📥 Saving uploaded file: {upload_file.filename}")
            async with aiofiles.open(temp_filepath, "wb") as buffer:
                content = await upload_file.read()
                await buffer.write(content)
            
            file_size = os.path.getsize(temp_filepath)
            print(f"   File size: {file_size / 1024 / 1024:.2f} MB")
            
            # Step 2: Process PDF content in process pool (CPU-intensive)
            print(f"🔧 Processing PDF content...")
            loop = asyncio.get_event_loop()
            content = await loop.run_in_executor(
                _pdf_process_pool,
                self._extract_pdf_content,
                temp_filepath
            )
            
            # Step 3: Create embedding chunks (CPU-intensive)
            print(f"🧩 Creating embedding chunks...")
            chunks = await loop.run_in_executor(
                _pdf_process_pool,
                self._create_embedding_chunks,
                content,
                upload_file.filename
            )
            
            if not chunks:
                raise HTTPException(
                    status_code=400,
                    detail="No extractable content found in PDF"
                )
            
            # Step 4: Add user metadata to chunks
            enriched_chunks = self._enrich_chunks_with_metadata(
                chunks, 
                upload_file.filename,
                user_id,
                tags,
                additional_metadata
            )
            
            # Step 5: Store in ChromaDB
            print(f"💾 Storing in ChromaDB collection: {self.collection_name}")
            stored_count = self._store_chunks_in_chromadb(enriched_chunks)
            
            # Step 6: Prepare response
            processing_time = (datetime.now() - start_time).total_seconds()
            
            result = {
                "success": True,
                "filename": upload_file.filename,
                "datasheet_name": upload_file.filename,
                "total_chunks": len(chunks),
                "documents_stored": stored_count,
                "processing_time_seconds": round(processing_time, 2),
                "collection_name": self.collection_name,
                "pages_processed": content['metadata']['pages'],
                "tables_found": len(content['tables']),
                "parameters_found": len(content['parameters']),
                "pins_found": len(content['pins']),
                "user_metadata": {
                    "uploaded_by": user_id,
                    "tags": tags or [],
                    "upload_timestamp": datetime.now().isoformat()
                },
                "chromadb_stats": {
                    "total_documents": self.collection.count(),
                    "datasheets_in_collection": len(self._list_datasheets())
                }
            }
            
            print(f"✅ Successfully processed {upload_file.filename}")
            print(f"   Chunks created: {len(chunks)}")
            print(f"   Documents stored: {stored_count}")
            print(f"   Processing time: {processing_time:.2f}s")
            
            return result
            
        except HTTPException:
            raise
        except Exception as e:
            print(f"❌ Error processing PDF: {e}")
            traceback.print_exc()
            raise HTTPException(
                status_code=500,
                detail=f"Failed to process PDF: {str(e)}"
            )
        finally:
            # Clean up temp file
            if os.path.exists(temp_filepath):
                try:
                    os.remove(temp_filepath)
                except:
                    pass
    
    def _extract_pdf_content(self, pdf_path: str) -> Dict[str, Any]:
        """Extract content from PDF using PyMuPDF (runs in process pool)"""
        print(f"📄 Extracting content from: {os.path.basename(pdf_path)}")
        
        try:
            doc = fitz.open(pdf_path)
            datasheet_name = os.path.basename(pdf_path)
            datasheet_id = hashlib.md5(datasheet_name.encode()).hexdigest()[:8]
            
            # Extract metadata
            metadata = {
                'title': doc.metadata.get('title', datasheet_name),
                'author': doc.metadata.get('author', ''),
                'pages': len(doc),
                'datasheet_name': datasheet_name,
                'datasheet_id': datasheet_id
            }
            
            all_content = {
                'metadata': metadata,
                'pages': [],
                'tables': [],
                'figures': [],
                'registers': [],
                'pins': [],
                'parameters': [],
                'warnings': [],
                'notes': []
            }
            
            # Process each page
            for page_num in range(len(doc)):
                try:
                    page_content = self._process_page(doc[page_num], page_num + 1)
                    all_content['pages'].append(page_content)
                    
                    # Collect specialized content
                    all_content['tables'].extend(page_content.get('tables', []))
                    all_content['figures'].extend(page_content.get('figures', []))
                    all_content['registers'].extend(page_content.get('registers', []))
                    all_content['pins'].extend(page_content.get('pins', []))
                    all_content['parameters'].extend(page_content.get('parameters', []))
                    all_content['warnings'].extend(page_content.get('warnings', []))
                    all_content['notes'].extend(page_content.get('notes', []))
                except Exception as e:
                    print(f"⚠️ Error processing page {page_num + 1}: {e}")
                    continue
            
            doc.close()
            
            print(f"✅ Extraction complete for {datasheet_name}:")
            print(f"   Pages: {metadata['pages']}")
            print(f"   Tables: {len(all_content['tables'])}")
            print(f"   Parameters: {len(all_content['parameters'])}")
            print(f"   Pins: {len(all_content['pins'])}")
            
            return all_content
            
        except Exception as e:
            print(f"❌ PDF extraction error: {e}")
            raise Exception(f"Failed to extract PDF content: {str(e)}")
    
    def _process_page(self, page, page_num: int) -> Dict[str, Any]:
        """Process a single PDF page"""
        page_content = {
            'page_number': page_num,
            'text_blocks': [],
            'tables': [],
            'figures': [],
            'registers': [],
            'pins': [],
            'parameters': [],
            'warnings': [],
            'notes': []
        }
        
        try:
            # Extract text with structure
            text_dict = page.get_text("dict")
            
            for block in text_dict.get("blocks", []):
                if block.get("type") == 0:  # Text block
                    try:
                        block_data = self._process_text_block(block, page_num)
                        if block_data:
                            page_content['text_blocks'].append(block_data)
                            
                            # Extract structured content
                            self._extract_structured_content(
                                block_data['text'], 
                                page_content, 
                                page_num
                            )
                    except:
                        continue
        except:
            pass
        
        # Extract tables
        try:
            tables = self._extract_tables_from_page(page, page_num)
            page_content['tables'].extend(tables)
        except:
            pass
        
        return page_content
    
    def _process_text_block(self, block: Dict, page_num: int) -> Optional[Dict[str, Any]]:
        """Process a text block"""
        try:
            text = ""
            font_sizes = []
            is_bold = False
            
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    span_text = span.get("text", "").strip()
                    if span_text:
                        text += span_text + " "
                        font_sizes.append(span.get("size", 0))
                        
                        # Check if bold
                        font_flags = span.get("flags", 0)
                        if font_flags & 2**4:  # Bold flag
                            is_bold = True
            
            text = re.sub(r'\s+', ' ', text).strip()
            
            # Skip garbage
            if not text or len(text) < 10:
                return None
            
            if self._is_garbage_text(text):
                return None
            
            # Determine content type
            content_type = self._classify_text_block(text, font_sizes, is_bold)
            
            return {
                'text': text,
                'page': page_num,
                'type': content_type,
                'font_size_avg': np.mean(font_sizes) if font_sizes else 0,
                'is_bold': is_bold
            }
        except:
            return None
    
    def _is_garbage_text(self, text: str) -> bool:
        """Check if text is garbage"""
        text = text.strip()
        
        if len(text) < 5:
            return True
        
        if re.match(r'^\d+$', text):
            return True
        
        garbage_patterns = [
            r'^\d+\s*/\s*\d+$',
            r'^Page\s+\d+$',
            r'^\d+\s*of\s*\d+$',
            r'^[0-9\s\-\.]+$',
            r'^©.*$',
            r'^Confidential.*$',
            r'^Rev\s*\d+',
        ]
        
        for pattern in garbage_patterns:
            if re.match(pattern, text, re.IGNORECASE):
                return True
        
        return False
    
    def _classify_text_block(self, text: str, font_sizes: List[float], is_bold: bool) -> str:
        """Classify text block type"""
        try:
            # Check patterns
            for pattern_name, pattern in self.patterns.items():
                if pattern.search(text):
                    if pattern_name == 'heading':
                        return 'heading'
                    elif pattern_name == 'table':
                        return 'table_reference'
                    elif pattern_name == 'figure':
                        return 'figure_reference'
                    elif pattern_name == 'register':
                        return 'register'
                    elif pattern_name == 'pin':
                        return 'pin_info'
                    elif pattern_name == 'warning':
                        return 'warning'
                    elif pattern_name == 'note':
                        return 'note'
            
            # Classify by formatting
            if is_bold and len(text.split()) < 10:
                return 'heading'
            
            if font_sizes and max(font_sizes) > 12:
                if len(text.split()) < 15:
                    return 'heading'
            
            return 'text'
        except:
            return 'text'
    
    def _extract_structured_content(self, text: str, page_content: Dict, page_num: int):
        """Extract structured content from text"""
        try:
            # Extract parameters
            param_matches = self.patterns['parameter'].finditer(text)
            for match in param_matches:
                param = {
                    'text': match.group(0),
                    'page': page_num,
                    'name': match.group(1) or match.group(4),
                    'value': match.group(2) or match.group(5),
                    'unit': match.group(3) or match.group(6)
                }
                page_content['parameters'].append(param)
        except:
            pass
    
    def _extract_tables_from_page(self, page, page_num: int) -> List[Dict[str, Any]]:
        """Extract tables from page"""
        tables = []
        
        try:
            found_tables = page.find_tables()
            if found_tables.tables:
                for table_idx, table in enumerate(found_tables.tables):
                    try:
                        table_data = table.extract()
                        if self._is_valid_table(table_data):
                            table_dict = {
                                'page': page_num,
                                'data': table_data,
                                'rows': len(table_data),
                                'cols': len(table_data[0]) if table_data else 0,
                                'method': 'builtin'
                            }
                            tables.append(table_dict)
                    except:
                        continue
        except:
            pass
        
        return tables
    
    def _is_valid_table(self, table_data: List[List[str]]) -> bool:
        """Check if table data is valid"""
        try:
            if not table_data or len(table_data) < 2:
                return False
            
            col_counts = [len(row) for row in table_data]
            if max(col_counts) < 2:
                return False
            
            return True
        except:
            return False
    
    def _create_embedding_chunks(self, content: Dict[str, Any], filename: str) -> List[Dict[str, Any]]:
        """Create chunks for embedding from extracted content"""
        chunks = []
        datasheet_name = content['metadata']['datasheet_name']
        datasheet_id = content['metadata']['datasheet_id']
        
        # Create chunks from each page
        for page in content['pages']:
            page_num = page['page_number']
            
            # Combine all text blocks into content
            page_text_parts = []
            
            # Add headings
            for block in page['text_blocks']:
                if block['type'] == 'heading':
                    page_text_parts.append(f"[HEADING] {block['text']}")
                else:
                    page_text_parts.append(block['text'])
            
            if page_text_parts:
                # Create larger chunks with overlap
                full_text = " ".join(page_text_parts)
                text_chunks = self._split_text_into_chunks(full_text, 1000, 200)
                
                for i, chunk_text in enumerate(text_chunks):
                    chunk_id = f"{datasheet_id}_p{page_num}_c{i}"
                    
                    # Get relevant metadata for this page
                    page_params = [p for p in content['parameters'] if p['page'] == page_num]
                    page_pins = [p for p in content['pins'] if p['page'] == page_num]
                    
                    chunk = {
                        'id': chunk_id,
                        'text': chunk_text,
                        'datasheet_name': datasheet_name,
                        'datasheet_id': datasheet_id,
                        'page': page_num,
                        'chunk_index': i,
                        'total_chunks': len(text_chunks),
                        'parameters': page_params[:5],  # Limit to 5 parameters
                        'pins': page_pins[:10]  # Limit to 10 pins
                    }
                    chunks.append(chunk)
        
        # Add table chunks
        for table in content['tables']:
            table_text = self._table_to_text(table['data'])
            if table_text:
                table_id = f"{datasheet_id}_t{table['page']}_{hash(table_text) % 1000}"
                chunks.append({
                    'id': table_id,
                    'text': f"[TABLE] {table_text}",
                    'datasheet_name': datasheet_name,
                    'datasheet_id': datasheet_id,
                    'page': table['page'],
                    'content_type': 'table',
                    'table_data': str(table['data'][:10])  # First 10 rows
                })
        
        return chunks
    
    def _split_text_into_chunks(self, text: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
        """Split text into overlapping chunks"""
        if len(text) <= chunk_size:
            return [text] if text.strip() else []
        
        chunks = []
        start = 0
        
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            
            # Don't split in middle of sentence if possible
            if end < len(text) and chunk[-1] not in '.!?\n':
                last_period = chunk.rfind('.')
                last_newline = chunk.rfind('\n')
                split_point = max(last_period, last_newline)
                if split_point > chunk_size * 0.5:
                    chunk = chunk[:split_point + 1]
                    end = start + split_point + 1
            
            chunks.append(chunk.strip())
            start = end - overlap
        
        return [c for c in chunks if c.strip()]
    
    def _table_to_text(self, table_data: List[List[str]]) -> str:
        """Convert table to text representation"""
        if not table_data:
            return ""
        
        text_parts = []
        for row in table_data[:15]:  # Limit to 15 rows
            row_text = " | ".join([str(cell).strip() for cell in row if cell])
            if row_text:
                text_parts.append(row_text)
        
        return "\n".join(text_parts)
    
    def _enrich_chunks_with_metadata(
        self,
        chunks: List[Dict[str, Any]],
        filename: str,
        user_id: Optional[str],
        tags: Optional[List[str]],
        additional_metadata: Optional[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Add metadata to chunks"""
        enriched = []
        
        for chunk in chunks:
            enriched_chunk = chunk.copy()
            
            # Add user metadata
            enriched_chunk['uploaded_by'] = user_id
            enriched_chunk['tags'] = tags or []
            enriched_chunk['upload_timestamp'] = datetime.now().isoformat()
            
            # Add additional metadata if provided
            if additional_metadata:
                enriched_chunk.update(additional_metadata)
            
            enriched.append(enriched_chunk)
        
        return enriched
    
    def _store_chunks_in_chromadb(self, chunks: List[Dict[str, Any]]) -> int:
        """Store chunks in ChromaDB"""
        if not chunks:
            return 0
        
        try:
            # Prepare data for ChromaDB
            ids = [chunk['id'] for chunk in chunks]
            documents = [chunk['text'] for chunk in chunks]
            metadatas = []
            
            for chunk in chunks:
                metadata = {
                    'datasheet_name': chunk.get('datasheet_name', 'Unknown'),
                    'datasheet_id': chunk.get('datasheet_id', 'Unknown'),
                    'page': chunk.get('page', 0),
                    'chunk_index': chunk.get('chunk_index', 0),
                    'total_chunks': chunk.get('total_chunks', len(chunks)),
                    'uploaded_by': chunk.get('uploaded_by', 'Unknown'),
                    'tags': str(chunk.get('tags', [])),
                    'upload_timestamp': chunk.get('upload_timestamp', datetime.now().isoformat()),
                    'content_type': chunk.get('content_type', 'text')
                }
                
                # Add parameters if present
                if 'parameters' in chunk:
                    metadata['parameters'] = str(chunk['parameters'][:5])
                
                # Add pins if present
                if 'pins' in chunk:
                    metadata['pins'] = str(chunk['pins'][:10])
                
                metadatas.append(metadata)
            
            # Add to collection
            self.collection.add(
                ids=ids,
                documents=documents,
                metadatas=metadatas
            )
            
            print(f"✅ Stored {len(chunks)} chunks in ChromaDB")
            return len(chunks)
            
        except Exception as e:
            print(f"❌ Error storing in ChromaDB: {e}")
            raise Exception(f"Failed to store chunks in ChromaDB: {str(e)}")
    
    def _list_datasheets(self) -> List[str]:
        """List all unique datasheets in the collection"""
        try:
            # Get all documents and extract unique datasheet names
            result = self.collection.get(include=['metadatas'])
            
            datasheets = set()
            for metadata in result.get('metadatas', []):
                if metadata and 'datasheet_name' in metadata:
                    datasheets.add(metadata['datasheet_name'])
            
            return list(datasheets)
        except Exception as e:
            print(f"❌ Error listing datasheets: {e}")
            return []

# Export for backward compatibility
upload_pdfs = PDFDatasheetUploadService
