"""
py_writer_utils.py - Utility functions for the Autonomous Coding Agent

This module provides helper functions for detecting and handling imports,
particularly for detecting local modules that need to be created during code generation.
"""

import re
from pathlib import Path
from typing import Dict, List, Set

def detect_missing_local_modules(project_files: List[Dict[str, str]]) -> Dict[str, List[str]]:
    """Analyze imports in all project files to detect references to local modules that don't exist yet.
    
    Args:
        project_files: List of dictionaries with 'file_path' and 'file_content' keys
        
    Returns:
        Dictionary mapping missing module names to lists of classes/objects imported from them
    """
    # Get existing module names (file stems without extension)
    existing_modules = [Path(file_info['file_path']).stem for file_info in project_files]
    
    # Pattern for 'from X import Y' statements, which often indicate local modules
    import_pattern = r"^\s*from\s+([\w\.]+)\s+import\s+([\w\.,\s]+)"
    
    # Standard library modules to exclude
    std_lib_modules = {
        "abc", "argparse", "asyncio", "base64", "collections", "configparser", "copy", "csv", "datetime", 
        "decimal", "email", "enum", "functools", "glob", "gzip", "hashlib", "http", "io", "itertools", "json", 
        "logging", "math", "multiprocessing", "os", "pathlib", "pickle", "queue", "random", "re", "shutil", 
        "socket", "sqlite3", "string", "subprocess", "sys", "tempfile", "threading", "time", "tkinter", 
        "traceback", "typing", "unittest", "urllib", "uuid", "warnings", "xml", "zipfile"
    }
    
    # Common third-party libraries that wouldn't be local modules
    common_third_party = {
        "numpy", "pandas", "matplotlib", "requests", "beautifulsoup4", "django", "flask", "sqlalchemy",
        "tensorflow", "pytorch", "pygame", "pillow", "opencv", "scikit", "selenium", "kivy", "pyside", "pyqt",
        "wxpython", "tkinter", "pytest", "unittest", "nose", "asyncio", "aiohttp", "fastapi", "dash", "streamlit"
    }
    
    # Dictionary to store missing modules and what's imported from them
    missing_modules = {}
    
    # Check each file for imports
    for file_info in project_files:
        content = file_info['file_content']
        matches = re.finditer(import_pattern, content, re.MULTILINE)
        
        for match in matches:
            module_name = match.group(1)  # Module being imported from
            imported_items = match.group(2)  # Items being imported
            
            # Only consider root module name (before any dots)
            root_module = module_name.split('.')[0]
            
            # Skip if it's a standard library or common third-party package
            if root_module in std_lib_modules or root_module in common_third_party:
                continue
                
            # If module doesn't exist yet and isn't a Python package, mark it as missing
            if root_module not in existing_modules:
                # Extract imported items (split by comma and strip whitespace)
                items = [item.strip() for item in imported_items.split(',')]
                
                # Update the missing_modules dictionary
                if root_module not in missing_modules:
                    missing_modules[root_module] = items
                else:
                    missing_modules[root_module].extend(items)
    
    # Remove duplicates in the imported items lists
    for module in missing_modules:
        missing_modules[module] = list(set(missing_modules[module]))
        
    return missing_modules

def generate_module_content(module_name: str, imported_items: List[str], is_game: bool = False) -> str:
    """Generate skeleton content for a missing module based on what's imported from it
    
    Args:
        module_name: Name of the module to generate
        imported_items: List of items imported from this module
        is_game: Whether this is part of a game project (adds pygame imports if True)
        
    Returns:
        String containing the generated content for the module
    """
    content = [f"# {module_name}.py - Auto-generated module"]
    
    # Add standard imports based on context
    if is_game:
        content.append("import pygame")
    
    content.append("import sys")
    content.append("")
    
    # Generate class or function definitions based on imported items
    for item in imported_items:
        # If it starts with a capital letter, likely a class
        if item and item[0].isupper():
            content.append(f"class {item}:")
            
            # Add appropriate constructor based on context
            if is_game and module_name == "settings":
                content.append("    def __init__(self):")
                content.append("        # Screen settings")
                content.append("        self.screen_width = 800")
                content.append("        self.screen_height = 600")
                content.append("        self.bg_color = (230, 230, 230)")
                content.append("")
                content.append("        # Layer settings")
                content.append("        self.ground_color = (210, 180, 140)  # Tan")
                content.append("        self.canopy_color = (0, 128, 0)      # Green")
                content.append("        self.fight_zone_color = (0, 0, 0, 0) # Transparent")
                content.append("        self.sky_color = (255, 255, 255)     # White clouds")
                content.append("")
                content.append("        # Scrolling speeds")
                content.append("        self.ground_speed = 1  # Slowest")
                content.append("        self.canopy_speed = 2")
                content.append("        self.fight_zone_speed = 0  # No scrolling for player area")
                content.append("        self.sky_speed = 3  # Fastest")
            elif is_game and "Layer" in item:
                content.append("    def __init__(self, name, color, speed, screen):")
                content.append("        self.name = name")
                content.append("        self.color = color")
                content.append("        self.speed = speed")
                content.append("        self.screen = screen")
                content.append("        self.offset = 0")
                content.append("")
                content.append("    def update(self):")
                content.append("        # Move the layer based on scroll speed")
                content.append("        self.offset = (self.offset + self.speed) % self.screen.get_width()")
                content.append("")
                content.append("    def draw(self):")
                content.append("        # Draw the layer")
                content.append("        width = self.screen.get_width()")
                content.append("        height = self.screen.get_height()")
                content.append("        ")
                content.append("        # For ground layer (tan)")
                content.append("        if self.name == 'Ground':")
                content.append("            pygame.draw.rect(self.screen, self.color, (0 - self.offset, height - 100, width, 100))")
                content.append("            pygame.draw.rect(self.screen, self.color, (width - self.offset, height - 100, width, 100))")
                content.append("        # For canopy layer (green circles)")
                content.append("        elif self.name == 'Canopy':")
                content.append("            for x in range(0, width * 2, 100):")
                content.append("                x_pos = (x - self.offset) % (width * 2)")
                content.append("                pygame.draw.circle(self.screen, self.color, (x_pos, height - 120), 30)")
                content.append("        # For sky layer (white circles for clouds)")
                content.append("        elif self.name == 'Sky':")
                content.append("            for x in range(0, width * 2, 150):")
                content.append("                x_pos = (x - self.offset) % (width * 2)")
                content.append("                pygame.draw.circle(self.screen, self.color, (x_pos, 50), 25)")
                content.append("                pygame.draw.circle(self.screen, self.color, (x_pos - 20, 60), 20)")
                content.append("                pygame.draw.circle(self.screen, self.color, (x_pos + 20, 60), 20)")
            else:
                content.append("    def __init__(self):")
                content.append("        # TODO: Add proper initialization")
                content.append("        pass")
                content.append("")
                content.append("    def update(self):")
                content.append("        # TODO: Implement update logic")
                content.append("        pass")
                content.append("")
                content.append("    def draw(self, screen):")
                content.append("        # TODO: Implement drawing logic")
                content.append("        pass")
        else:
            # If not capitalized, likely a function
            content.append(f"def {item}():")
            content.append("    # TODO: Implement this function")
            content.append("    pass")
        
        # Add a blank line after each item
        content.append("")
    
    return "\n".join(content)
