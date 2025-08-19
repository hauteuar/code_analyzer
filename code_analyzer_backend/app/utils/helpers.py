# app/utils/helpers.py
import re
import hashlib
from typing import Optional, Dict, Any

def generate_friendly_name(component_name: str, component_type: str) -> str:
    """Generate friendly business name from component name."""
    name_lower = component_name.lower().replace('-', ' ').replace('_', ' ')
    
    # Business patterns
    patterns = {
        'calc': 'Calculation and computation module',
        'edit': 'Data editing and validation module',
        'upd': 'Update processing module',
        'add': 'Data addition module',
        'del': 'Data deletion module',
        'rpt': 'Report generation module',
        'val': 'Validation processing module',
        'fmt': 'Data formatting module',
        'conv': 'Data conversion module',
        'proc': 'General processing module',
        'ctrl': 'Control and coordination module',
        'util': 'Utility functions module',
        'main': 'Main program entry point',
        'sub': 'Subroutine module',
        'init': 'Initialization module',
        'term': 'Termination module',
        'customer': 'Customer management module',
        'order': 'Order processing module',
        'account': 'Account management module',
        'invoice': 'Invoice processing module',
        'payment': 'Payment processing module',
        'inventory': 'Inventory management module'
    }
    
    for pattern, description in patterns.items():
        if pattern in name_lower:
            return description
    
    # Default based on type
    type_descriptions = {
        'program': f'Business program: {component_name}',
        'copybook': f'Data structure: {component_name}',
        'jcl': f'Job control: {component_name}',
        'procedure': f'Processing procedure: {component_name}',
        'db2': f'Database component: {component_name}'
    }
    
    return type_descriptions.get(component_type, f'{component_type.title()} component: {component_name}')

def calculate_file_hash(file_content: bytes) -> str:
    """Calculate SHA-256 hash of file content."""
    return hashlib.sha256(file_content).hexdigest()

def normalize_cobol_name(name: str) -> str:
    """Normalize COBOL name for comparison."""
    return name.upper().replace('-', '_').strip()

def extract_pic_info(pic_clause: str) -> Dict[str, Any]:
    """Extract information from PIC clause."""
    if not pic_clause:
        return {"type": "unknown", "length": 0, "decimal_places": 0}
    
    pic_upper = pic_clause.upper()
    info = {"type": "unknown", "length": 0, "decimal_places": 0}
    
    # Determine type
    if 'X' in pic_upper:
        info["type"] = "alphanumeric"
    elif '9' in pic_upper:
        info["type"] = "numeric"
        if 'V' in pic_upper:
            info["type"] = "decimal"
    elif 'A' in pic_upper:
        info["type"] = "alphabetic"
    
    # Calculate length
    try:
        # Handle parentheses notation like X(10) or 9(5)V99
        if '(' in pic_upper:
            # Extract number from parentheses
            matches = re.findall(r'\((\d+)\)', pic_upper)
            if matches:
                info["length"] = int(matches[0])
        else:
            # Count character occurrences
            info["length"] = pic_upper.count('X') + pic_upper.count('9') + pic_upper.count('A')
        
        # Handle decimal places for numeric fields
        if 'V' in pic_upper and '9' in pic_upper:
            v_pos = pic_upper.find('V')
            after_v = pic_upper[v_pos + 1:]
            info["decimal_places"] = after_v.count('9')
            
            # Handle parentheses after V
            decimal_match = re.search(r'V.*\((\d+)\)', pic_upper)
            if decimal_match:
                info["decimal_places"] = int(decimal_match.group(1))
    
    except (ValueError, IndexError):
        pass
    
    return info

def format_business_purpose(raw_purpose: Optional[str]) -> str:
    """Format and clean business purpose text."""
    if not raw_purpose:
        return "Purpose to be determined"
    
    # Clean up the text
    cleaned = raw_purpose.strip()
    
    # Ensure it starts with capital letter
    if cleaned and not cleaned[0].isupper():
        cleaned = cleaned[0].upper() + cleaned[1:]
    
    # Ensure it ends with period
    if cleaned and not cleaned.endswith('.'):
        cleaned += '.'
    
    return cleaned

def parse_cobol_level(level_str: str) -> int:
    """Parse COBOL level number."""
    try:
        # Remove leading zeros and convert
        return int(level_str.lstrip('0') or '0')
    except (ValueError, TypeError):
        return 0

def is_group_item(level: str, pic_clause: Optional[str]) -> bool:
    """Determine if a field is a group item."""
    try:
        level_num = parse_cobol_level(level)
        # Group items typically don't have PIC clauses and have levels < 49
        return level_num < 49 and not pic_clause
    except:
        return False

def extract_cobol_comments(source_lines: list) -> list:
    """Extract comments from COBOL source code."""
    comments = []
    for line_num, line in enumerate(source_lines, 1):
        stripped = line.strip()
        if stripped.startswith('*') or (len(line) > 6 and line[6] == '*'):
            comments.append({
                "line_number": line_num,
                "comment": stripped.lstrip('*').strip()
            })
    return comments

def detect_cobol_dialect(source_code: str) -> str:
    """Detect COBOL dialect from source code."""
    source_upper = source_code.upper()
    
    # Check for IBM Enterprise COBOL features
    if any(keyword in source_upper for keyword in ['EXEC SQL', 'EXEC CICS', 'CBL', 'PROCESS']):
        return "IBM Enterprise COBOL"
    
    # Check for Micro Focus features
    if any(keyword in source_upper for keyword in ['$SET', 'CALL-CONVENTION', 'REPOSITORY']):
        return "Micro Focus COBOL"
    
    # Check for GNU COBOL features
    if any(keyword in source_upper for keyword in ['>>SOURCE', 'FUNCTION-ID']):
        return "GNU COBOL"
    
    return "Standard COBOL"
