import re
from typing import List, Dict, Any

class CobolPatterns:
    """COBOL code pattern recognition utilities."""
    
    def __init__(self):
        # Compile regex patterns for better performance
        self.move_to_pattern = re.compile(r'MOVE\s+.*\s+TO\s+(\w+)', re.IGNORECASE)
        self.move_from_pattern = re.compile(r'MOVE\s+(\w+)\s+TO\s+', re.IGNORECASE)
        self.if_pattern = re.compile(r'IF\s+(\w+)', re.IGNORECASE)
        self.compute_pattern = re.compile(r'COMPUTE\s+(\w+)', re.IGNORECASE)
        self.add_pattern = re.compile(r'ADD\s+.*\s+TO\s+(\w+)', re.IGNORECASE)
        self.subtract_pattern = re.compile(r'SUBTRACT\s+.*\s+FROM\s+(\w+)', re.IGNORECASE)
        
    def is_move_to_field(self, line: str, field_name: str) -> bool:
        """Check if line moves value TO the field."""
        match = self.move_to_pattern.search(line)
        return match and match.group(1).upper() == field_name.upper()
    
    def is_move_from_field(self, line: str, field_name: str) -> bool:
        """Check if line moves value FROM the field."""
        match = self.move_from_pattern.search(line)
        return match and match.group(1).upper() == field_name.upper()
    
    def is_comparison(self, line: str, field_name: str) -> bool:
        """Check if line contains comparison with field."""
        line_upper = line.upper()
        field_upper = field_name.upper()
        
        if field_upper not in line_upper:
            return False
        
        comparison_keywords = ['IF', 'WHEN', 'UNTIL', 'WHILE']
        comparison_operators = ['=', '<', '>', '<=', '>=', '<>', 'EQUAL', 'GREATER', 'LESS']
        
        has_comparison_keyword = any(keyword in line_upper for keyword in comparison_keywords)
        has_comparison_operator = any(op in line_upper for op in comparison_operators)
        
        return has_comparison_keyword or has_comparison_operator
    
    def is_calculation(self, line: str, field_name: str) -> bool:
        """Check if line contains calculation with field."""
        line_upper = line.upper()
        field_upper = field_name.upper()
        
        if field_upper not in line_upper:
            return False
        
        calc_keywords = ['COMPUTE', 'ADD', 'SUBTRACT', 'MULTIPLY', 'DIVIDE']
        return any(keyword in line_upper for keyword in calc_keywords)
    
    def is_validation(self, line: str, field_name: str) -> bool:
        """Check if line contains validation logic for field."""
        line_upper = line.upper()
        field_upper = field_name.upper()
        
        if field_upper not in line_upper:
            return False
        
        validation_patterns = [
            'NUMERIC', 'ALPHABETIC', 'ALPHANUMERIC',
            'SPACE', 'SPACES', 'ZERO', 'ZEROS',
            'NOT', 'INVALID', 'ERROR'
        ]
        
        return any(pattern in line_upper for pattern in validation_patterns)
