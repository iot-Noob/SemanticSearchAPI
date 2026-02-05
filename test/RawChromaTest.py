#!/usr/bin/env python3
"""
ChromaDB Query Tester - Direct Script
Loads your existing ChromaDB and tests queries
"""

import chromadb
from chromadb.utils import embedding_functions
import time
import sys
import os
from typing import List, Dict, Any
import json

def load_chroma_db(path: str = "./chromadb"):
    """Load ChromaDB from the given path"""
    print(f"🔍 Loading ChromaDB from: {path}")
    
    # Check if directory exists
    if not os.path.exists(path):
        print(f"❌ Directory not found: {path}")
        return None
    
    try:
        # Initialize client with your exact configuration
        client = chromadb.PersistentClient(path=path)
        
        # Use the same embedding function as your RAG script
        embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="BAAI/bge-base-en-v1.5",
            normalize_embeddings=True,
            device="cpu"
        )
        
        # Get the collection (same name as your RAG script)
        collection = client.get_collection(
            name="all_datasheets",
            embedding_function=embedding_fn
        )
        
        # Get document count
        count = collection.count()
        print(f"✅ Successfully loaded ChromaDB")
        print(f"📊 Collection: 'all_datasheets'")
        print(f"📚 Total documents: {count}")
        
        # Show some sample metadata if available
        if count > 0:
            # Get first few documents to show structure
            results = collection.peek(limit=3)
            if results.get('metadatas'):
                print(f"\n📄 Sample metadata structure:")
                for i, meta in enumerate(results['metadatas']):
                    print(f"  Doc {i+1}: {json.dumps(meta, indent=2)}")
        
        return collection
    
    except Exception as e:
        print(f"❌ Failed to load ChromaDB: {e}")
        return None

def query_chroma(collection, query_text: str, n_results: int = 5):
    """Query the ChromaDB collection"""
    print(f"\n🔍 Querying: '{query_text}'")
    print(f"📊 Requesting {n_results} results")
    
    start_time = time.time()
    
    try:
        results = collection.query(
            query_texts=[query_text],
            n_results=n_results,
            include=["documents", "metadatas", "distances"]
        )
        
        query_time = time.time() - start_time
        
        print(f"⏱️  Query time: {query_time:.3f} seconds")
        
        if not results['documents'] or not results['documents'][0]:
            print("❌ No results found")
            return None
        
        return results
    
    except Exception as e:
        print(f"❌ Query failed: {e}")
        return None

def display_results(results: Dict[str, Any], query_text: str):
    """Display query results in a readable format"""
    if not results:
        return
    
    documents = results['documents'][0]
    metadatas = results['metadatas'][0] if results.get('metadatas') else []
    distances = results['distances'][0] if results.get('distances') else []
    
    print(f"\n{'='*80}")
    print(f"📋 RESULTS for: '{query_text}'")
    print(f"{'='*80}")
    print(f"📊 Found {len(documents)} relevant documents\n")
    
    for i, (doc, meta, dist) in enumerate(zip(documents, metadatas, distances)):
        similarity = 1 - dist if dist <= 1 else 0
        
        print(f"📄 Result {i+1}:")
        print(f"   Similarity: {similarity:.4f} (Distance: {dist:.4f})")
        
        # Display metadata
        if meta:
            datasheet = meta.get('datasheet_name', meta.get('datasheet', 'Unknown'))
            page = meta.get('page', 'N/A')
            content_type = meta.get('content_type', meta.get('type', 'text'))
            
            print(f"   Source: {datasheet}")
            print(f"   Page: {page}")
            print(f"   Type: {content_type}")
            
            # Show other metadata keys
            other_meta = {k: v for k, v in meta.items() 
                         if k not in ['datasheet_name', 'datasheet', 'page', 'content_type', 'type']}
            if other_meta:
                print(f"   Other metadata: {other_meta}")
        
        # Display document excerpt (cleaned)
        cleaned_doc = clean_document_content(doc)
        print(f"   Content: {cleaned_doc[:300]}...")
        print("-" * 80)

def clean_document_content(content: str) -> str:
    """Clean document content (same as your RAG script)"""
    import re
    
    prefixes = [
        '[HEADING] ', '[TEXT] ', '[TABLE] ', '[PIN INFO] ', 
        '[REGISTER] ', '[FIGURE REF] ', 'Datasheet: '
    ]
    
    for prefix in prefixes:
        content = content.replace(prefix, '')
    
    content = re.sub(r'\s+', ' ', content)
    content = content.strip()
    
    return content

def test_common_queries(collection):
    """Test common queries from your RAG script"""
    test_queries = [
        "What is the pin configuration of ATMEGA48P?",
        "Explain MAX7219 shutdown mode",
        "What does D2 do in AT89S52?",
        "MAX7219 electrical characteristics",
        "AT89S52 power consumption specifications",
        "ATMEGA48P interrupt vectors",
        "MAX7219 digit multiplexing",
        "AT89S52 oscillator circuit",
        "ATMEGA48P watchdog timer",
        "MAX7219 display test mode",
    ]
    
    print(f"\n{'#'*80}")
    print("🧪 RUNNING TEST QUERIES")
    print(f"{'#'*80}")
    
    for i, query in enumerate(test_queries, 1):
        print(f"\n[{i}/{len(test_queries)}] Testing: '{query}'")
        
        results = query_chroma(collection, query, n_results=3)
        if results:
            display_results(results, query)
        
        # Small delay to avoid overwhelming
        time.sleep(0.5)

def interactive_mode(collection):
    """Interactive query mode"""
    print(f"\n{'#'*80}")
    print("💬 INTERACTIVE QUERY MODE")
    print(f"{'#'*80}")
    print("\n💡 Example queries:")
    print("  - 'ATMEGA48P pin functions'")
    print("  - 'MAX7219 register configuration'")
    print("  - 'AT89S52 memory organization'")
    print("  - 'MCU power consumption'")
    print("\n💡 Commands:")
    print("  'stats' - Show collection statistics")
    print("  'peek N' - Peek at first N documents")
    print("  'test' - Run test queries")
    print("  'exit' - Quit")
    print(f"{'-'*80}")
    
    while True:
        try:
            user_input = input("\n❓ Enter query: ").strip()
            
            if user_input.lower() in ['exit', 'quit', 'q']:
                print("👋 Goodbye!")
                break
            
            elif user_input.lower() == 'stats':
                count = collection.count()
                print(f"\n📊 Collection Statistics:")
                print(f"   Name: all_datasheets")
                print(f"   Document count: {count}")
                
                # Try to get metadata statistics
                try:
                    results = collection.peek(limit=min(10, count))
                    if results.get('metadatas'):
                        datasheets = set()
                        for meta in results['metadatas']:
                            datasheet = meta.get('datasheet_name', meta.get('datasheet', 'Unknown'))
                            datasheets.add(datasheet)
                        
                        print(f"   Sample datasheets: {', '.join(list(datasheets)[:5])}")
                except:
                    pass
                continue
            
            elif user_input.lower().startswith('peek '):
                try:
                    n = int(user_input.split()[1])
                    results = collection.peek(limit=n)
                    
                    print(f"\n👀 First {n} documents:")
                    for i, (doc, meta) in enumerate(zip(results['documents'], results['metadatas'])):
                        print(f"\n  [{i+1}] {clean_document_content(doc)[:150]}...")
                        print(f"      Metadata: {meta}")
                except Exception as e:
                    print(f"❌ Error: {e}")
                continue
            
            elif user_input.lower() == 'test':
                test_common_queries(collection)
                continue
            
            elif not user_input:
                continue
            
            # Normal query
            try:
                n_results = input("   Number of results (default 5): ").strip()
                n_results = int(n_results) if n_results else 5
            except:
                n_results = 5
            
            results = query_chroma(collection, user_input, n_results)
            if results:
                display_results(results, user_input)
            else:
                print("⚠️  No results found or query failed")
            
        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"❌ Error: {e}")

def analyze_collection_structure(collection):
    """Analyze the structure of the collection"""
    print(f"\n🔬 ANALYZING COLLECTION STRUCTURE")
    print(f"{'='*60}")
    
    try:
        count = collection.count()
        print(f"📊 Total documents: {count}")
        
        if count == 0:
            print("⚠️  Collection is empty!")
            return
        
        # Get sample documents
        sample_size = min(10, count)
        results = collection.peek(limit=sample_size)
        
        # Analyze metadata fields
        if results.get('metadatas'):
            all_metadata_keys = set()
            datasheet_names = set()
            content_types = set()
            
            for meta in results['metadatas']:
                all_metadata_keys.update(meta.keys())
                
                if 'datasheet_name' in meta:
                    datasheet_names.add(meta['datasheet_name'])
                elif 'datasheet' in meta:
                    datasheet_names.add(meta['datasheet'])
                
                if 'content_type' in meta:
                    content_types.add(meta['content_type'])
                elif 'type' in meta:
                    content_types.add(meta['type'])
            
            print(f"\n📋 Metadata analysis ({sample_size} samples):")
            print(f"   Metadata fields: {sorted(all_metadata_keys)}")
            
            if datasheet_names:
                print(f"   Datasheet names: {sorted(datasheet_names)}")
            
            if content_types:
                print(f"   Content types: {sorted(content_types)}")
        
        # Analyze document content
        if results.get('documents'):
            print(f"\n📝 Document content analysis:")
            
            avg_length = sum(len(doc) for doc in results['documents']) / len(results['documents'])
            print(f"   Average document length: {avg_length:.0f} characters")
            
            # Check for your special prefixes
            prefixes = ['[HEADING]', '[TEXT]', '[TABLE]', '[PIN INFO]', '[REGISTER]']
            prefix_counts = {prefix: 0 for prefix in prefixes}
            
            for doc in results['documents']:
                for prefix in prefixes:
                    if prefix in doc:
                        prefix_counts[prefix] += 1
            
            print(f"   Document type prefixes:")
            for prefix, count in prefix_counts.items():
                if count > 0:
                    print(f"     {prefix}: {count}/{sample_size} documents")
        
        # Try a test query to verify retrieval works
        print(f"\n🧪 Testing retrieval with sample query...")
        test_results = query_chroma(collection, "microcontroller", n_results=2)
        if test_results and test_results['documents'][0]:
            print(f"✅ Retrieval test passed")
        else:
            print(f"⚠️  Retrieval test failed or no results")
        
    except Exception as e:
        print(f"❌ Analysis failed: {e}")

def main():
    """Main function"""
    print(f"{'='*80}")
    print("🔬 CHROMADB QUERY TESTER")
    print(f"{'='*80}")
    
    # Configuration
    chroma_path = "./chroma_unified_datasheets"
    
    # Load ChromaDB
    collection = load_chroma_db(chroma_path)
    
    if not collection:
        print(f"\n❌ Could not load ChromaDB. Please check:")
        print(f"   1. Path exists: {os.path.abspath(chroma_path)}")
        print(f"   2. Collection name: 'all_datasheets'")
        print(f"   3. Embedding model: 'BAAI/bge-base-en-v1.5'")
        print(f"\n💡 Try running your RAG script first to ensure ChromaDB is created")
        return
    
    # Analyze collection structure
    analyze_collection_structure(collection)
    
    # Menu
    while True:
        print(f"\n{'='*80}")
        print("📋 MENU")
        print(f"{'='*80}")
        print("1. Interactive query mode")
        print("2. Run test queries")
        print("3. Show collection stats")
        print("4. Peek at documents")
        print("5. Test specific query")
        print("6. Exit")
        
        try:
            choice = input("\nSelect option (1-6): ").strip()
            
            if choice == '1':
                interactive_mode(collection)
            
            elif choice == '2':
                test_common_queries(collection)
            
            elif choice == '3':
                count = collection.count()
                print(f"\n📊 Collection: 'all_datasheets'")
                print(f"   Documents: {count}")
                print(f"   Path: {os.path.abspath(chroma_path)}")
                print(f"   Model: BAAI/bge-base-en-v1.5")
            
            elif choice == '4':
                try:
                    n = int(input("Number of documents to peek: ").strip())
                    results = collection.peek(limit=n)
                    
                    print(f"\n👀 First {n} documents:")
                    for i, (doc, meta) in enumerate(zip(results['documents'], results['metadatas'])):
                        print(f"\n[{i+1}] Metadata: {meta}")
                        print(f"    Content: {clean_document_content(doc)[:200]}...")
                except Exception as e:
                    print(f"❌ Error: {e}")
            
            elif choice == '5':
                query = input("Enter query: ").strip()
                if query:
                    n_results = input("Number of results (default 5): ").strip()
                    n_results = int(n_results) if n_results else 5
                    
                    results = query_chroma(collection, query, n_results)
                    if results:
                        display_results(results, query)
            
            elif choice == '6':
                print("👋 Goodbye!")
                break
            
            else:
                print("⚠️  Invalid choice")
        
        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()