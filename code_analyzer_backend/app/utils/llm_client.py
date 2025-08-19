# app/utils/llm_client.py
import aiohttp
import asyncio
import logging
import json
import tiktoken
from typing import Dict, List, Any, Optional, Tuple
import os
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class LLMConfig:
    """LLM Configuration with chunking support."""
    endpoint: str = "http://localhost:8000/v1/completions"
    model: str = "gpt-3.5-turbo"
    max_tokens: int = 4096
    temperature: float = 0.1
    timeout: int = 120
    max_prompt_tokens: int = 6000  # Leave buffer for response
    chunk_overlap: int = 200       # Overlap between chunks

class TokenCounter:
    """Token counting utility."""
    
    def __init__(self, model_name: str = "gpt-3.5-turbo"):
        try:
            self.encoding = tiktoken.encoding_for_model(model_name)
        except Exception:
            # Fallback to cl100k_base encoding
            self.encoding = tiktoken.get_encoding("cl100k_base")
    
    def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        try:
            return len(self.encoding.encode(text))
        except Exception:
            # Fallback: rough estimation (1 token ≈ 4 characters)
            return len(text) // 4
    
    def truncate_to_tokens(self, text: str, max_tokens: int) -> str:
        """Truncate text to fit within token limit."""
        try:
            tokens = self.encoding.encode(text)
            if len(tokens) <= max_tokens:
                return text
            
            truncated_tokens = tokens[:max_tokens]
            return self.encoding.decode(truncated_tokens)
        except Exception:
            # Fallback: character-based truncation
            max_chars = max_tokens * 4
            return text[:max_chars] if len(text) > max_chars else text

class PromptChunker:
    """Smart prompt chunking for large content."""
    
    def __init__(self, token_counter: TokenCounter, max_tokens: int = 6000, overlap: int = 200):
        self.token_counter = token_counter
        self.max_tokens = max_tokens
        self.overlap = overlap
    
    def chunk_prompt(self, system_prompt: str, user_prompt: str, context_data: str) -> List[Dict[str, str]]:
        """Chunk a large prompt into smaller pieces."""
        system_tokens = self.token_counter.count_tokens(system_prompt)
        user_base_tokens = self.token_counter.count_tokens(user_prompt.replace("{context_data}", ""))
        
        # Reserve tokens for system and user prompts
        available_tokens = self.max_tokens - system_tokens - user_base_tokens - 100  # Buffer
        
        if available_tokens <= 0:
            # If base prompts are too long, truncate them
            logger.warning("Base prompts too long, truncating...")
            system_prompt = self.token_counter.truncate_to_tokens(system_prompt, 1000)
            user_prompt = self.token_counter.truncate_to_tokens(user_prompt.replace("{context_data}", ""), 1000)
            available_tokens = self.max_tokens - 2100  # Conservative estimate
        
        context_tokens = self.token_counter.count_tokens(context_data)
        
        if context_tokens <= available_tokens:
            # No chunking needed
            return [{
                "system": system_prompt,
                "user": user_prompt.replace("{context_data}", context_data),
                "chunk_index": 0,
                "total_chunks": 1
            }]
        
        # Split context into chunks
        chunks = self._split_context_intelligently(context_data, available_tokens)
        
        prompt_chunks = []
        for i, chunk in enumerate(chunks):
            chunk_prompt = user_prompt.replace("{context_data}", chunk)
            if len(chunks) > 1:
                chunk_prompt += f"\n\n[This is chunk {i+1} of {len(chunks)} - please analyze this portion and I will provide remaining chunks]"
            
            prompt_chunks.append({
                "system": system_prompt,
                "user": chunk_prompt,
                "chunk_index": i,
                "total_chunks": len(chunks)
            })
        
        return prompt_chunks
    
    def _split_context_intelligently(self, context: str, max_tokens: int) -> List[str]:
        """Split context intelligently by preserving structure."""
        # Try to split by logical boundaries
        chunks = []
        
        # Split by major sections first
        sections = self._split_by_sections(context)
        
        current_chunk = ""
        current_tokens = 0
        
        for section in sections:
            section_tokens = self.token_counter.count_tokens(section)
            
            if current_tokens + section_tokens <= max_tokens:
                # Add to current chunk
                current_chunk += section + "\n\n"
                current_tokens += section_tokens
            else:
                # Start new chunk
                if current_chunk:
                    chunks.append(current_chunk.strip())
                
                # If section is too large, split it further
                if section_tokens > max_tokens:
                    sub_chunks = self._split_large_section(section, max_tokens)
                    chunks.extend(sub_chunks[:-1])  # Add all but last
                    current_chunk = sub_chunks[-1] if sub_chunks else ""
                    current_tokens = self.token_counter.count_tokens(current_chunk)
                else:
                    current_chunk = section + "\n\n"
                    current_tokens = section_tokens
        
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        return chunks if chunks else [context[:max_tokens * 4]]  # Fallback
    
    def _split_by_sections(self, text: str) -> List[str]:
        """Split text by logical sections."""
        # Look for common section markers
        section_markers = [
            "IDENTIFICATION DIVISION",
            "DATA DIVISION",
            "PROCEDURE DIVISION",
            "WORKING-STORAGE SECTION",
            "FILE SECTION",
            "LINKAGE SECTION",
            "COMPONENT:",
            "FIELDS:",
            "DEPENDENCIES:",
            "SOURCE CODE:",
            "ANALYSIS:",
            "BUSINESS RULES:"
        ]
        
        sections = []
        current_section = ""
        lines = text.split('\n')
        
        for line in lines:
            line_upper = line.strip().upper()
            is_section_start = any(marker in line_upper for marker in section_markers)
            
            if is_section_start and current_section:
                sections.append(current_section)
                current_section = line + "\n"
            else:
                current_section += line + "\n"
        
        if current_section:
            sections.append(current_section)
        
        return sections if sections else [text]
    
    def _split_large_section(self, section: str, max_tokens: int) -> List[str]:
        """Split a large section into smaller pieces."""
        lines = section.split('\n')
        chunks = []
        current_chunk = ""
        
        for line in lines:
            test_chunk = current_chunk + line + "\n"
            if self.token_counter.count_tokens(test_chunk) <= max_tokens:
                current_chunk = test_chunk
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = line + "\n"
        
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        return chunks if chunks else [section[:max_tokens * 4]]

class ChunkedLLMResponse:
    """Container for chunked LLM responses."""
    
    def __init__(self):
        self.chunks = []
        self.combined_content = ""
        self.total_tokens = 0
        self.confidence_scores = []
    
    def add_chunk_response(self, response: Dict[str, Any], chunk_index: int):
        """Add a chunk response."""
        self.chunks.append({
            "chunk_index": chunk_index,
            "content": response.get("content", ""),
            "tokens": response.get("usage", {}).get("total_tokens", 0),
            "confidence": self._extract_confidence(response.get("content", ""))
        })
        
        self.total_tokens += response.get("usage", {}).get("total_tokens", 0)
    
    def _extract_confidence(self, content: str) -> int:
        """Extract confidence score from content."""
        try:
            # Look for confidence in JSON response
            if "confidence" in content:
                import re
                match = re.search(r'"confidence":\s*(\d+)', content)
                if match:
                    return int(match.group(1))
        except:
            pass
        return 75  # Default confidence
    
    def combine_responses(self) -> Dict[str, Any]:
        """Combine chunked responses intelligently."""
        if len(self.chunks) == 1:
            return {
                "content": self.chunks[0]["content"],
                "usage": {"total_tokens": self.total_tokens},
                "chunked": False,
                "confidence": self.chunks[0]["confidence"]
            }
        
        # Combine JSON responses
        combined_data = self._combine_json_responses()
        
        if combined_data:
            return {
                "content": json.dumps(combined_data, indent=2),
                "usage": {"total_tokens": self.total_tokens},
                "chunked": True,
                "chunks_processed": len(self.chunks),
                "confidence": sum(self.confidence_scores) // len(self.confidence_scores) if self.confidence_scores else 75
            }
        else:
            # Fallback: concatenate text responses
            combined_text = "\n\n".join([chunk["content"] for chunk in self.chunks])
            return {
                "content": combined_text,
                "usage": {"total_tokens": self.total_tokens},
                "chunked": True,
                "chunks_processed": len(self.chunks),
                "confidence": 70
            }
    
    def _combine_json_responses(self) -> Optional[Dict[str, Any]]:
        """Combine JSON responses from multiple chunks."""
        try:
            combined = {}
            lists_to_merge = {}
            
            for chunk in self.chunks:
                try:
                    data = json.loads(chunk["content"])
                    
                    for key, value in data.items():
                        if isinstance(value, list):
                            if key not in lists_to_merge:
                                lists_to_merge[key] = []
                            lists_to_merge[key].extend(value)
                        elif isinstance(value, dict):
                            if key not in combined:
                                combined[key] = {}
                            combined[key].update(value)
                        elif key not in combined:
                            combined[key] = value
                        
                except json.JSONDecodeError:
                    continue
            
            # Merge lists back into combined
            combined.update(lists_to_merge)
            
            # Add metadata
            combined["analysis_metadata"] = {
                "chunks_processed": len(self.chunks),
                "total_tokens": self.total_tokens,
                "chunked_analysis": True
            }
            
            return combined if combined else None
            
        except Exception as e:
            logger.error(f"Error combining JSON responses: {e}")
            return None

class LLMClient:
    """Enhanced LLM client with intelligent chunking."""
    
    def __init__(self, config: Optional[LLMConfig] = None):
        self.config = config or LLMConfig()
        self.session = None
        self.token_counter = TokenCounter(self.config.model)
        self.chunker = PromptChunker(self.token_counter, self.config.max_prompt_tokens, self.config.chunk_overlap)
        
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create aiohttp session."""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=self.config.timeout)
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session
    
    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None
    ) -> Dict[str, Any]:
        """Send chat completion request with automatic chunking."""
        try:
            # Extract system and user messages
            system_message = ""
            user_message = ""
            
            for msg in messages:
                if msg.get("role") == "system":
                    system_message = msg.get("content", "")
                elif msg.get("role") == "user":
                    user_message = msg.get("content", "")
            
            # Check if chunking is needed
            total_tokens = self.token_counter.count_tokens(system_message + user_message)
            
            if total_tokens <= self.config.max_prompt_tokens:
                # No chunking needed
                return await self._single_completion(messages, temperature, max_tokens, model)
            else:
                # Use chunking
                logger.info(f"Large prompt detected ({total_tokens} tokens), using chunking...")
                return await self._chunked_completion(system_message, user_message, temperature, max_tokens, model)
                
        except Exception as e:
            logger.error(f"Chat completion error: {e}")
            return self._create_mock_response(messages)
    
    async def _single_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None
    ) -> Dict[str, Any]:
        """Single LLM completion call."""
        payload = {
            "model": model or self.config.model,
            "messages": messages,
            "temperature": temperature or self.config.temperature,
            "max_tokens": max_tokens or self.config.max_tokens,
            "stream": False
        }
        
        session = await self._get_session()
        
        # Try primary endpoint
        try:
            async with session.post(self.config.endpoint, json=payload) as response:
                if response.status == 200:
                    result = await response.json()
                    return self._process_response(result)
                else:
                    error_text = await response.text()
                    logger.warning(f"LLM endpoint error {response.status}: {error_text}")
        except Exception as e:
            logger.warning(f"Primary LLM endpoint failed: {e}")
        
        # Try fallback endpoints
        fallback_endpoints = [
            "http://localhost:11434/v1/chat/completions",  # Ollama
            "http://localhost:5000/v1/completions",        # Local server
        ]
        
        for endpoint in fallback_endpoints:
            try:
                async with session.post(endpoint, json=payload) as response:
                    if response.status == 200:
                        result = await response.json()
                        return self._process_response(result)
            except Exception as e:
                logger.debug(f"Fallback endpoint {endpoint} failed: {e}")
                continue
        
        # All endpoints failed
        logger.warning("All LLM endpoints failed, returning mock response")
        return self._create_mock_response(messages)
    
    async def _chunked_completion(
        self,
        system_message: str,
        user_message: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None
    ) -> Dict[str, Any]:
        """Chunked LLM completion for large prompts."""
        try:
            # Extract context data (look for common patterns)
            context_data = self._extract_context_from_message(user_message)
            
            # Create chunks
            chunks = self.chunker.chunk_prompt(system_message, user_message, context_data)
            
            logger.info(f"Split into {len(chunks)} chunks for processing")
            
            # Process each chunk
            chunked_response = ChunkedLLMResponse()
            
            for chunk_info in chunks:
                chunk_messages = [
                    {"role": "system", "content": chunk_info["system"]},
                    {"role": "user", "content": chunk_info["user"]}
                ]
                
                # Add delay between chunks to avoid rate limiting
                if chunk_info["chunk_index"] > 0:
                    await asyncio.sleep(1)
                
                chunk_response = await self._single_completion(
                    chunk_messages, temperature, max_tokens, model
                )
                
                chunked_response.add_chunk_response(chunk_response, chunk_info["chunk_index"])
            
            # Combine responses
            return chunked_response.combine_responses()
            
        except Exception as e:
            logger.error(f"Chunked completion failed: {e}")
            return self._create_mock_response([
                {"role": "system", "content": system_message},
                {"role": "user", "content": user_message}
            ])
    
    def _extract_context_from_message(self, message: str) -> str:
        """Extract the large context data from user message."""
        # Look for common context patterns
        patterns = [
            "SOURCE CODE:",
            "FIELDS:",
            "DEPENDENCIES:",
            "COMPONENT:",
            "ANALYSIS INSTRUCTIONS:"
        ]
        
        for pattern in patterns:
            if pattern in message:
                start_idx = message.find(pattern)
                # Extract from this pattern to end or next pattern
                context_start = start_idx
                
                # Find next pattern or use end of message
                context_end = len(message)
                for other_pattern in patterns:
                    if other_pattern != pattern:
                        next_idx = message.find(other_pattern, start_idx + len(pattern))
                        if next_idx != -1 and next_idx < context_end:
                            context_end = next_idx
                
                return message[context_start:context_end]
        
        # If no patterns found, assume entire message after first line is context
        lines = message.split('\n')
        if len(lines) > 10:  # Only if substantial content
            return '\n'.join(lines[2:])  # Skip first 2 lines (usually instructions)
        
        return message
    
    def _process_response(self, response: Dict[str, Any]) -> Dict[str, Any]:
        """Process LLM response."""
        try:
            # Handle OpenAI-style response
            if "choices" in response and response["choices"]:
                choice = response["choices"][0]
                content = choice.get("message", {}).get("content", "")
                
                return {
                    "content": content,
                    "usage": response.get("usage", {}),
                    "model": response.get("model", "unknown")
                }
            
            # Handle direct content response
            elif "content" in response:
                return response
            
            # Handle text response
            elif "text" in response:
                return {
                    "content": response["text"],
                    "usage": response.get("usage", {}),
                    "model": response.get("model", "unknown")
                }
            
            else:
                logger.warning(f"Unexpected response format: {response}")
                return {
                    "content": str(response),
                    "usage": {},
                    "model": "unknown"
                }
                
        except Exception as e:
            logger.error(f"Error processing LLM response: {e}")
            return {
                "content": "Error processing response",
                "usage": {},
                "model": "error"
            }
    
    def _create_mock_response(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        """Create mock response when LLM is unavailable."""
        user_message = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_message = msg.get("content", "")
                break
        
        # Generate contextual mock response
        mock_content = self._generate_mock_content(user_message)
        
        return {
            "content": mock_content,
            "usage": {"total_tokens": 0, "prompt_tokens": 0, "completion_tokens": 0},
            "model": "mock",
            "mock": True
        }
    
    def _generate_mock_content(self, user_message: str) -> str:
        """Generate contextual mock content."""
        message_lower = user_message.lower()
        
        if "business" in message_lower and "purpose" in message_lower:
            return json.dumps({
                "business_purpose": "Core business processing component with data validation and transformation logic",
                "business_rules": [
                    "Validates input data formats and ranges",
                    "Applies business logic transformations", 
                    "Handles error conditions and logging"
                ],
                "criticality_assessment": "High - Core business function",
                "confidence": 75,
                "analysis_metadata": {
                    "chunked_analysis": "chunked" in user_message,
                    "mock_response": True
                }
            })
        
        elif "field" in message_lower and "usage" in message_lower:
            return json.dumps({
                "field_usage_patterns": {
                    "WS-CUSTOMER-ID": {
                        "usage_type": "INPUT",
                        "description": "Customer identifier used for lookups"
                    },
                    "WS-AMOUNT": {
                        "usage_type": "PROCESSING", 
                        "description": "Monetary amount for calculations"
                    }
                },
                "optimization_suggestions": [
                    "Consider field size optimization",
                    "Add validation for critical fields"
                ],
                "confidence": 70,
                "analysis_metadata": {
                    "chunked_analysis": "chunked" in user_message,
                    "mock_response": True
                }
            })
        
        elif "dependencies" in message_lower:
            return json.dumps({
                "dependency_network": {
                    "total_dependencies": 3,
                    "missing_dependencies": 1
                },
                "critical_paths": [
                    {"target": "CUSTOMER-LOOKUP", "criticality": "high"}
                ],
                "confidence": 80,
                "analysis_metadata": {
                    "chunked_analysis": "chunked" in user_message,
                    "mock_response": True
                }
            })
        
        else:
            return "I understand you're asking about code analysis. The LLM service is currently unavailable, but I can help with basic component information and system navigation."
    
    async def close(self):
        """Close the aiohttp session."""
        if self.session and not self.session.closed:
            await self.session.close()

# Helper function for easy chunking testing
async def test_chunking():
    """Test the chunking functionality."""
    client = LLMClient()
    
    # Create a large test prompt
    large_context = "SOURCE CODE:\n" + "01 FIELD-NAME PIC X(100).\n" * 1000
    
    system_msg = "You are a COBOL analyst."
    user_msg = f"Analyze this component:\n{large_context}\nProvide detailed analysis."
    
    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg}
    ]
    
    result = await client.chat_completion(messages)
    print(f"Chunked: {result.get('chunked', False)}")
    print(f"Chunks processed: {result.get('chunks_processed', 1)}")
    print(f"Total tokens: {result.get('usage', {}).get('total_tokens', 0)}")
    
    await client.close()

if __name__ == "__main__":
    asyncio.run(test_chunking())
