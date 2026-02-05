
import os
import hashlib
import traceback
from typing import List, Dict, Any, Optional
from datetime import datetime
import shutil
import re
import fitz  # PyMuPDF
import numpy as np
import chromadb
from chromadb.utils import embedding_functions
from fastapi import UploadFile, HTTPException
from App.core.settings import settings
class PDFDatasheetUploadService:
    """
    Service class for uploading and processing PDF datasheets to existing ChromaDB
    """
    
    def __init__(
        self,
  
    ):
        """
        Initialize the upload service
        
        Args:
            chroma_db_path: Path to existing ChromaDB
            collection_name: Collection name in ChromaDB
            embedding_model: Embedding model to use
            temp_upload_dir: Temporary directory for file uploads
        """
        self.chroma_db_path =settings.CHROMADB_PATH
        self.collection_name =settings.COLLECTION_NAME
        self.embedding_model =settings.HUGGINGFACE_MODEL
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
    
    def upload_and_process_pdf(
        self,
        upload_file: UploadFile,
        user_id: Optional[str] = None,
        tags: Optional[List[str]] = None,
        additional_metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Main method to upload and process a PDF datasheet
        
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
            # Step 1: Save uploaded file temporarily
            print(f"📥 Saving uploaded file: {upload_file.filename}")
            with open(temp_filepath, "wb") as buffer:
                shutil.copyfileobj(upload_file.file, buffer)
            
            file_size = os.path.getsize(temp_filepath)
            print(f"   File size: {file_size / 1024 / 1024:.2f} MB")
            
            # Step 2: Process PDF content
            print(f"🔧 Processing PDF content...")
            content = self._extract_pdf_content(temp_filepath)
            
            # Step 3: Create embedding chunks
            print(f"🧩 Creating embedding chunks...")
            chunks = self._create_embedding_chunks(content, upload_file.filename)
            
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
        """
        Extract content from PDF using PyMuPDF
        """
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
    
    def _create_embedding_chunks(
        self, 
        content: Dict[str, Any], 
        datasheet_name: str,
        max_chunk_size: int = 800
    ) -> List[Dict[str, Any]]:
        """Create chunks for embedding"""
        chunks = []
        chunk_counter = 0
        
        datasheet_id = hashlib.md5(datasheet_name.encode()).hexdigest()[:8]
        
        # Process text blocks
        for page_data in content['pages']:
            for block in page_data['text_blocks']:
                chunk = self._create_text_chunk(block, chunk_counter, datasheet_name, datasheet_id)
                if chunk:
                    chunks.append(chunk)
                    chunk_counter += 1
            
            # Process tables
            for table in page_data['tables']:
                chunk = self._create_table_chunk(table, chunk_counter, datasheet_name, datasheet_id)
                if chunk:
                    chunks.append(chunk)
                    chunk_counter += 1
        
        # Create summary chunks
        if content['parameters']:
            chunk = self._create_parameters_summary(content['parameters'], chunk_counter, datasheet_name, datasheet_id)
            if chunk:
                chunks.append(chunk)
                chunk_counter += 1
        
        if content['pins']:
            chunk = self._create_pins_summary(content['pins'], chunk_counter, datasheet_name, datasheet_id)
            if chunk:
                chunks.append(chunk)
                chunk_counter += 1
        
        print(f"✅ Created {len(chunks)} chunks for {datasheet_name}")
        return chunks
    
    def _create_text_chunk(self, block: Dict[str, Any], chunk_id: int, 
                          datasheet_name: str, datasheet_id: str) -> Optional[Dict[str, Any]]:
        """Create chunk from text block"""
        try:
            text = block['text']
            
            if len(text) < 20:
                return None
            
            # Context prefix
            context_map = {
                'heading': "[HEADING] ",
                'table_reference': "[TABLE REF] ",
                'figure_reference': "[FIGURE REF] ",
                'register': "[REGISTER] ",
                'pin_info': "[PIN INFO] ",
                'warning': "[WARNING] ",
                'note': "[NOTE] ",
                'text': "[TEXT] "
            }
            
            prefix = context_map.get(block['type'], "[TEXT] ")
            enhanced_text = f"{prefix}Datasheet: {datasheet_name} | Page {block['page']}: {text}"
            
            metadata = {
                'datasheet_name': datasheet_name,
                'datasheet_id': datasheet_id,
                'page': block['page'],
                'content_type': block['type'],
                'chunk_id': f"{datasheet_id}_{chunk_id}",
                'is_heading': block['type'] == 'heading',
                'is_technical': block['type'] in ['register', 'pin_info', 'warning', 'note'],
                'import_time': datetime.now().isoformat()
            }
            
            if block.get('is_bold'):
                metadata['is_bold'] = True
            
            unique_id = hashlib.md5(f"{datasheet_id}_{enhanced_text}_{chunk_id}".encode()).hexdigest()
            
            return {
                'id': unique_id,
                'text': enhanced_text,
                'metadata': metadata
            }
        except:
            return None
    
    def _create_table_chunk(self, table: Dict[str, Any], chunk_id: int,
                           datasheet_name: str, datasheet_id: str) -> Optional[Dict[str, Any]]:
        """Create chunk from table"""
        try:
            if 'data' not in table or not table['data']:
                return None
            
            # Convert table to text
            table_text = self._table_to_readable_text(table['data'])
            if not table_text:
                return None
            
            enhanced_text = f"[TABLE] Datasheet: {datasheet_name} | Page {table['page']}:\n{table_text}"
            
            metadata = {
                'datasheet_name': datasheet_name,
                'datasheet_id': datasheet_id,
                'page': table['page'],
                'content_type': 'table',
                'table_rows': table.get('rows', 0),
                'table_cols': table.get('cols', 0),
                'chunk_id': f"{datasheet_id}_table_{chunk_id}",
                'import_time': datetime.now().isoformat()
            }
            
            unique_id = hashlib.md5(f"{datasheet_id}_{enhanced_text}_{chunk_id}".encode()).hexdigest()
            
            return {
                'id': unique_id,
                'text': enhanced_text,
                'metadata': metadata
            }
        except:
            return None
    
    def _table_to_readable_text(self, table_data: List[List[str]]) -> str:
        """Convert table to readable text"""
        try:
            if not table_data:
                return ""
            
            col_widths = [0] * max(len(row) for row in table_data)
            for row in table_data:
                for i, cell in enumerate(row):
                    if i < len(col_widths):
                        col_widths[i] = max(col_widths[i], len(str(cell).strip()))
            
            lines = []
            for i, row in enumerate(table_data):
                row_parts = []
                for j, cell in enumerate(row):
                    if j < len(col_widths):
                        cell_str = str(cell).strip() if cell else ""
                        row_parts.append(cell_str.ljust(col_widths[j] + 1))
                
                line = " | ".join(row_parts).strip()
                lines.append(line)
                
                if i == 0 and len(table_data) > 1:
                    separator = "-+-".join(["-" * w for w in col_widths])
                    lines.append(separator)
            
            return "\n".join(lines)
        except:
            return ""
    
    def _create_parameters_summary(self, parameters: List[Dict], chunk_id: int,
                                 datasheet_name: str, datasheet_id: str) -> Optional[Dict[str, Any]]:
        """Create parameters summary chunk"""
        try:
            param_text = f"PARAMETERS SUMMARY for {datasheet_name}:\n"
            for param in parameters[:20]:
                name = param.get('name', '')
                value = param.get('value', '')
                unit = param.get('unit', '')
                if name and value:
                    param_text += f"- {name}: {value} {unit}\n"
            
            metadata = {
                'datasheet_name': datasheet_name,
                'datasheet_id': datasheet_id,
                'content_type': 'parameters_summary',
                'parameter_count': len(parameters),
                'chunk_id': f"{datasheet_id}_params_{chunk_id}",
                'import_time': datetime.now().isoformat()
            }
            
            unique_id = hashlib.md5(f"{datasheet_id}_{param_text}_{chunk_id}".encode()).hexdigest()
            
            return {
                'id': unique_id,
                'text': param_text,
                'metadata': metadata
            }
        except:
            return None
    
    def _create_pins_summary(self, pins: List[Dict], chunk_id: int,
                           datasheet_name: str, datasheet_id: str) -> Optional[Dict[str, Any]]:
        """Create pins summary chunk"""
        try:
            pin_text = f"PIN INFORMATION for {datasheet_name}:\n"
            seen_pins = set()
            
            for pin in pins:
                pin_ref = pin.get('text', '')
                if pin_ref and pin_ref not in seen_pins:
                    pin_text += f"- {pin_ref}\n"
                    seen_pins.add(pin_ref)
            
            metadata = {
                'datasheet_name': datasheet_name,
                'datasheet_id': datasheet_id,
                'content_type': 'pins_summary',
                'pin_count': len(seen_pins),
                'chunk_id': f"{datasheet_id}_pins_{chunk_id}",
                'import_time': datetime.now().isoformat()
            }
            
            unique_id = hashlib.md5(f"{datasheet_id}_{pin_text}_{chunk_id}".encode()).hexdigest()
            
            return {
                'id': unique_id,
                'text': pin_text,
                'metadata': metadata
            }
        except:
            return None
    
    def _enrich_chunks_with_metadata(
        self,
        chunks: List[Dict[str, Any]],
        filename: str,
        user_id: Optional[str],
        tags: Optional[List[str]],
        additional_metadata: Optional[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Add user metadata to chunks"""
        enriched_chunks = []
        
        for chunk in chunks:
            enriched_chunk = chunk.copy()
            metadata = enriched_chunk['metadata'].copy()
            
            # Add user metadata
            metadata['uploaded_by'] = user_id or 'anonymous'
            metadata['upload_timestamp'] = datetime.now().isoformat()
            metadata['original_filename'] = filename
            
            if tags:
                metadata['user_tags'] = tags
            
            if additional_metadata:
                metadata['additional_metadata'] = additional_metadata
            
            enriched_chunk['metadata'] = metadata
            enriched_chunks.append(enriched_chunk)
        
        return enriched_chunks
    
    def _store_chunks_in_chromadb(self, chunks: List[Dict[str, Any]]) -> int:
        """Store chunks in ChromaDB"""
        if not chunks:
            return 0
        
        try:
            # Prepare data
            ids = [chunk['id'] for chunk in chunks]
            documents = [chunk['text'] for chunk in chunks]
            metadatas = [chunk['metadata'] for chunk in chunks]
            
            # Store in batches
            batch_size = 50
            total_stored = 0
            failed_chunks = 0
            
            for i in range(0, len(ids), batch_size):
                end_idx = min(i + batch_size, len(ids))
                
                batch_ids = ids[i:end_idx]
                batch_docs = documents[i:end_idx]
                batch_meta = metadatas[i:end_idx]
                
                try:
                    self.collection.add(
                        ids=batch_ids,
                        documents=batch_docs,
                        metadatas=batch_meta
                    )
                    stored = len(batch_ids)
                    total_stored += stored
                    print(f"📦 Stored batch {i//batch_size + 1}: {stored} documents")
                except Exception as e:
                    print(f"⚠️ Batch error: {e}")
                    # Try individually
                    for j in range(len(batch_ids)):
                        try:
                            self.collection.add(
                                ids=[batch_ids[j]],
                                documents=[batch_docs[j]],
                                metadatas=[batch_meta[j]]
                            )
                            total_stored += 1
                        except Exception as e2:
                            print(f"   Failed to store chunk {j}: {e2}")
                            failed_chunks += 1
            
            if failed_chunks > 0:
                print(f"⚠️ Failed to store {failed_chunks} chunks")
            
            print(f"✅ Total stored: {total_stored}/{len(chunks)}")
            return total_stored
            
        except Exception as e:
            print(f"❌ ChromaDB storage error: {e}")
            raise Exception(f"Failed to store in ChromaDB: {str(e)}")
    
    def _list_datasheets(self) -> List[str]:
        """List all datasheets in collection"""
        try:
            all_metadatas = self.collection.get(include=['metadatas'])['metadatas']
            datasheet_names = set()
            
            for meta in all_metadatas:
                if 'datasheet_name' in meta:
                    datasheet_names.add(meta['datasheet_name'])
            
            return sorted(list(datasheet_names))
        except:
            return []
    
    def check_datasheet_exists(self, filename: str) -> bool:
        """Check if datasheet already exists"""
        datasheets = self._list_datasheets()
        return filename in datasheets
    
    def get_collection_stats(self) -> Dict[str, Any]:
        """Get collection statistics"""
        try:
            total_docs = self.collection.count()
            datasheets = self._list_datasheets()
            
            return {
                'collection_name': self.collection_name,
                'total_documents': total_docs,
                'total_datasheets': len(datasheets),
                'datasheets': datasheets[:50],  # First 50
                'embedding_model': self.embedding_model,
                'chroma_db_path': self.chroma_db_path,
                'status': 'healthy'
            }
        except Exception as e:
            return {
                'status': 'error',
                'error': str(e)
            }
    
    def cleanup_temp_files(self, older_than_hours: int = 24) -> Dict[str, Any]:
        """Clean up temporary files"""
        try:
            deleted_files = []
            deleted_size = 0
            
            if not os.path.exists(self.temp_upload_dir):
                return {
                    'deleted_files': 0,
                    'deleted_size_mb': 0,
                    'message': 'Temp directory does not exist'
                }
            
            cutoff_time = datetime.now().timestamp() - (older_than_hours * 3600)
            
            for filename in os.listdir(self.temp_upload_dir):
                filepath = os.path.join(self.temp_upload_dir, filename)
                
                if os.path.isfile(filepath):
                    file_mtime = os.path.getmtime(filepath)
                    
                    if file_mtime < cutoff_time:
                        try:
                            file_size = os.path.getsize(filepath)
                            os.remove(filepath)
                            deleted_files.append(filename)
                            deleted_size += file_size
                        except Exception as e:
                            print(f"❌ Failed to delete {filename}: {e}")
            
            return {
                'deleted_files': len(deleted_files),
                'deleted_size_mb': round(deleted_size / (1024 * 1024), 2),
                'files': deleted_files[:20],
                'message': f'Cleaned up files older than {older_than_hours} hours'
            }
            
        except Exception as e:
            raise Exception(f"Cleanup failed: {str(e)}")
        
upload_pdfs=PDFDatasheetUploadService()