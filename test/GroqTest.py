# test/simple_groq_test.py - SIMPLER VERSION
import asyncio
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

async def simple_test():
    """Simplest test of Groq client"""
    from App.repository.groq_client import groq_client
    
    # 1. Initialize
    print("Initializing Groq client...")
    await groq_client.initialize()
    
    if not groq_client.is_available():
        print("ERROR: Groq client not available. Check API key.")
        return
    
    # 2. Simple generation
    print("\nTesting simple generation...")
    result = await groq_client.generate("Hello! Say 'Test successful'")
    
    if result["success"]:
        print(result)
        print(f"SUCCESS: {result['content']}")
    else:
        print(f"FAILED: {result['error']}")
 

if __name__ == "__main__":
    asyncio.run(simple_test())