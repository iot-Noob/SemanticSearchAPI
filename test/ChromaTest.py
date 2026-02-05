# test/ChromaTest.py
import sys
import os
from pathlib import Path
from dotenv import load_dotenv

# Get the absolute path to the project root
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Load environment variables
env_path = project_root / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
    print("✅ Loaded .env file")

# Now import
from App.repository.chroma_client import get_chroma_client, close_chroma_client
import asyncio

async def test():
    try:
        print("\n🚀 Testing ChromaDB Client...")
        
        # Get the client instance
        client = await get_chroma_client()
        
        print(f"📚 Default collection name: {client.collection_name}")
        print(f"🤖 Embedding model: {client.embedding_model}")
        print(f"📁 Persist directory: {client.persist_directory}")
        
        # First, check what collections exist
        print("\n1️⃣ Checking collections...")
        collections = await client.list_collections(force_refresh=True)
        print(f"📦 Found {len(collections)} collections:")
        
        for col in collections:
            print(f"   - {col.name}: {col.count} documents")
        
        # Check if 'all_datasheets' exists
        target_collection = "all_datasheets"
        collection_exists = any(col.name == target_collection for col in collections)
        
        if not collection_exists:
            print(f"\n❌ Collection '{target_collection}' not found!")
            print(f"✅ Default collection is: '{client.collection_name}'")
            print(f"ℹ️ Trying to use default collection instead...")
            target_collection = client.collection_name
        
        # Try the query
        print(f"\n2️⃣ Querying '{target_collection}' for 'ATMEGA328P'...")
        try:
            res = await client.query(
                ["ATMEGA328P"],
                n_results=4,
                collection_name=target_collection
            )
            
            print(f"\n📊 Query Results:")
            print(f"   Collection: {res.collection_name}")
            print(f"   Query time: {res.query_time:.3f}s")
            print(f"   Documents found: {len(res.documents)}")
            print(f"   Model used: {res.model_used}")
            
            if res.documents:
                print(f"\n📄 Retrieved documents:")
                for i, (doc, distance) in enumerate(zip(res.documents, res.distances)):
                    similarity = 1 - distance
                    print(f"\n   Document {i+1}:")
                    print(f"      Similarity: {similarity:.3f}")
                    print(f"      Distance: {distance:.3f}")
                    print(f"      Content: {doc[:150]}...")
                    
                    # Show metadata if available
                    if i < len(res.metadatas):
                        meta = res.metadatas[i]
                        print(f"      Metadata: {meta}")
            else:
                print(f"\n⚠️ No documents found!")
                print(f"   The collection might be empty or no matching documents.")
                
                # Check what's actually in the collection
                print(f"\n3️⃣ Checking collection contents...")
                try:
                    # Get sample documents from the collection
                    test_query = await client.query(
                        [""],  # Empty query to get random docs
                        n_results=3,
                        collection_name=target_collection
                    )
                    
                    if test_query.documents:
                        print(f"   Sample documents in collection:")
                        for i, doc in enumerate(test_query.documents):
                            print(f"      {i+1}. {doc[:100]}...")
                    else:
                        print(f"   Collection appears to be completely empty.")
                        
                except Exception as e:
                    print(f"   ❌ Error checking collection: {e}")
        
        except Exception as e:
            print(f"❌ Query failed: {e}")
            import traceback
            traceback.print_exc()
        
        # Test a simpler query
        print(f"\n4️⃣ Testing with simpler query 'microcontroller'...")
        try:
            simple_res = await client.query(
                ["microcontroller"],
                n_results=3,
                collection_name=target_collection
            )
            
            print(f"   Found {len(simple_res.documents)} documents for 'microcontroller'")
            
            if simple_res.documents:
                for i, doc in enumerate(simple_res.documents[:2]):  # Show first 2
                    print(f"      {i+1}. {doc[:80]}...")
        
        except Exception as e:
            print(f"   ❌ Simple query failed: {e}")
        
        # Close client
        await close_chroma_client()
        print("\n✅ Test completed!")
        
    except Exception as e:
        print(f"\n❌ Error testing chroma: {e}")
        import traceback
        traceback.print_exc()
        
        try:
            await close_chroma_client()
        except:
            pass

if __name__ == "__main__":
    asyncio.run(test())