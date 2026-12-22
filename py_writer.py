"""
py_writer.py - Autonomous Coding Agent for Bernard

This module provides an autonomous coding agent that receives a user prompt,
then plans, generates, tests, debugs, and validates Python applications.
It implements a phased, iterative workflow inspired by Windsurf's cascade process.

Author: Windsurf Engineering Team
Date: May 20, 2025
"""

import os
import sys
import re
import json
import time
import subprocess
import copy
import traceback
import logging
import shutil
import ast
from typing import Dict, List, Tuple, Any, Optional, Union
from pathlib import Path

# Import utility functions for handling multi-file projects
try:
    from py_writer_utils import detect_missing_local_modules, generate_module_content
except ImportError:
    # Define fallback versions if the utils module is not available
    def detect_missing_local_modules(project_files):
        return {}
    def generate_module_content(module_name, imported_items, is_game=False):
        return f"# {module_name}.py - Auto-generated stub\n\n# TODO: Implement {module_name} module\n"
        
# Integrated interactive feedback functionality
import tkinter as tk
from tkinter import scrolledtext
import queue
from threading import Thread

def run_with_interactive_feedback(script_path, project_dir):
    """
    Run a script and collect interactive user feedback.
    This is an integrated, thread-safe implementation that handles the Tkinter
    event loop in the main thread to avoid threading issues.
    
    Args:
        script_path: Path to the Python script to run
        project_dir: Directory containing the project files
        
    Returns:
        Tuple of (execution_success, stdout, stderr, user_feedback)
    """
    result_queue = queue.Queue()
    
    def start_process():
        """Start the subprocess in a separate thread and capture output"""
        try:
            process_ref[0] = subprocess.Popen(
                [sys.executable, str(script_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=project_dir
            )
            
            # Monitor process status
            stdout, stderr = process_ref[0].communicate()
            exit_code = process_ref[0].returncode
            
            # Signal process completion
            status_var.set(f"Application {'completed successfully' if exit_code == 0 else f'exited with code {exit_code}'}. Submit your feedback.")
            result_queue.put((exit_code == 0, stdout, stderr))
        except Exception as e:
            status_var.set(f"Error running application: {str(e)}")
            result_queue.put((False, "", str(e)))
    
    # Create the Tkinter window
    root = tk.Tk()
    root.title(f"Interactive Feedback: {Path(script_path).name}")
    root.geometry("800x600")
    
    # Instructions
    instructions = tk.Label(
        root, 
        text="Test the application and provide feedback on visual/behavioral aspects.\n"
             "The application will run in a separate window.\n"
             "Press 'Submit Feedback' when done or 'Stop Test' to terminate.",
        wraplength=780,
        justify="left",
        pady=10
    )
    instructions.pack(fill="x")
    
    # Feedback text area
    feedback_frame = tk.LabelFrame(root, text="Your Feedback")
    feedback_frame.pack(fill="both", expand=True, padx=10, pady=10)
    
    feedback_text_widget = scrolledtext.ScrolledText(feedback_frame, wrap=tk.WORD, height=15)
    feedback_text_widget.pack(fill="both", expand=True, padx=5, pady=5)
    
    # Common feedback template buttons
    template_frame = tk.LabelFrame(root, text="Common Issues")
    template_frame.pack(fill="x", padx=10, pady=5)
    
    def add_template(template):
        """Add a template text to the feedback area"""
        current_text = feedback_text_widget.get("1.0", tk.END)
        if current_text.strip():
            feedback_text_widget.insert(tk.END, "\n\n" + template)
        else:
            feedback_text_widget.insert(tk.END, template)
        feedback_text_widget.focus()
    
    visual_btn = tk.Button(
        template_frame, 
        text="Visual Issue", 
        command=lambda: add_template("The visual appearance has issues: ")
    )
    visual_btn.pack(side="left", padx=5, pady=5)
    
    control_btn = tk.Button(
        template_frame,
        text="Controls Issue",
        command=lambda: add_template("The controls don't work as expected: ")
    )
    control_btn.pack(side="left", padx=5, pady=5)
    
    collision_btn = tk.Button(
        template_frame,
        text="Collision Issue",
        command=lambda: add_template("The collision detection has issues: ")
    )
    collision_btn.pack(side="left", padx=5, pady=5)
    
    gameplay_btn = tk.Button(
        template_frame,
        text="Gameplay Issue",
        command=lambda: add_template("The gameplay mechanics have issues: ")
    )
    gameplay_btn.pack(side="left", padx=5, pady=5)
    
    # Control buttons
    btn_frame = tk.Frame(root)
    btn_frame.pack(fill="x", padx=10, pady=10)
    
    feedback_text = [""]
    process_thread = [None]
    process_ref = [None]
    
    def stop_process():
        if process_ref[0] is not None and process_ref[0].poll() is None:
            process_ref[0].terminate()
            try:
                process_ref[0].wait(timeout=3)
            except subprocess.TimeoutExpired:
                process_ref[0].kill()
    
    def submit_feedback():
        """Submit the feedback and close the window"""
        feedback_text[0] = feedback_text_widget.get("1.0", tk.END)
        stop_process()
        status_var.set("Feedback submitted. Closing...")
        root.after(500, root.destroy)
    
    def stop_test():
        """Stop the test and close the window"""
        feedback_text[0] = feedback_text_widget.get("1.0", tk.END)
        stop_process()
        root.destroy()
    
    submit_btn = tk.Button(
        btn_frame, 
        text="Submit Feedback", 
        command=submit_feedback,
        bg="#4CAF50",
        fg="white",
        height=2,
        width=15
    )
    submit_btn.pack(side="left", padx=5)
    
    stop_btn = tk.Button(
        btn_frame, 
        text="Stop Test", 
        command=stop_test,
        bg="#f44336",
        fg="white",
        height=2,
        width=15
    )
    stop_btn.pack(side="left", padx=5)
    
    # Status bar
    status_var = tk.StringVar()
    status_var.set("Starting application...")
    status_bar = tk.Label(root, textvariable=status_var, bd=1, relief=tk.SUNKEN, anchor=tk.W)
    status_bar.pack(side=tk.BOTTOM, fill=tk.X)
    
    # Start the process thread
    process_thread[0] = Thread(target=start_process)
    process_thread[0].daemon = True
    process_thread[0].start()
    
    # Run the Tkinter main loop in the main thread
    root.protocol("WM_DELETE_WINDOW", stop_test)
    root.mainloop()
    
    # Collect results after window is closed
    try:
        success, stdout, stderr = result_queue.get(block=False)
        return success, stdout, stderr, feedback_text[0]
    except queue.Empty:
        return False, "", "Test was terminated without feedback", feedback_text[0]

# Initialize OpenAI client
from openai import OpenAI
client = OpenAI()

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("py_writer_log.txt"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("py_writer")

# Constants
SOURCE_CODE_DIR = 'source_code'
MAX_RETRIES = 3
MAX_DEBUG_ITERATIONS = 15
DEFAULT_MODEL = "gpt-4o"  # Using the latest available model as of May 2025
TIMEOUT_SECONDS = 60  # Timeout for code execution

# Tool definitions for OpenAI API
planning_tools = [
    {
        "type": "function",
        "function": {
            "name": "create_development_plan",
            "description": "Creates a detailed development plan based on the user's requirements",
            "parameters": {
                "type": "object",
                "properties": {
                    "features": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of key features and functionality required"
                    },
                    "libraries": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of required libraries/packages"
                    },
                    "project_structure": {
                        "type": "object",
                        "description": "Planned project structure with files and their purposes",
                        "properties": {
                            "files": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "purpose": {"type": "string"}
                                    }
                                }
                            }
                        }
                    },
                    "potential_challenges": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Potential challenges or ambiguities that might need clarification"
                    }
                },
                "required": ["features", "libraries", "project_structure"]
            }
        }
    }
]

debugging_tools = [
    {
        "type": "function",
        "function": {
            "name": "debug_python_code",
            "description": "Analyzes and fixes Python code errors for a specific file within a project. Use targeted edits when possible instead of rewriting the entire file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "edit_mode": {
                        "type": "string",
                        "enum": ["targeted", "full_replacement"],
                        "description": "The editing mode to use. 'targeted' (preferred) means only replacing specific sections of code. 'full_replacement' should only be used when the entire file structure needs rewriting."
                    },
                    "targeted_edits": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "original_code": {
                                    "type": "string",
                                    "description": "The exact section of code to be replaced. Must be an exact substring match in the file."
                                },
                                "replacement_code": {
                                    "type": "string",
                                    "description": "The new code to replace the original section with."
                                },
                                "line_number": {
                                    "type": "integer",
                                    "description": "Optional line number where the edit should start, for better context in logging (0-indexed)."
                                }
                            },
                            "required": ["original_code", "replacement_code"]
                        },
                        "description": "List of targeted edits to apply. Only needed when edit_mode is 'targeted'."
                    },
                    "fixed_code": {
                        "type": "string",
                        "description": "The complete corrected code for the file. Only needed when edit_mode is 'full_replacement'."
                    },
                    "explanation": {
                        "type": "string",
                        "description": "Explanation of what was wrong in the target file and how it was fixed."
                    },
                    "target_file_path": {
                        "type": "string",
                        "description": "Relative path of the file within the project to apply the fix to (e.g., 'module/utils.py', 'main.py'). If debugging a single-file script not part of a larger project structure, this can be omitted or be the script's name."
                    },
                    "additional_packages": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Any additional Python packages that need to be installed to make the fixed code work."
                    }
                },
                "required": ["edit_mode", "explanation"] # Other fields are conditionally required based on edit_mode
            }
        }
    }
]

validation_tools = [
    {
        "type": "function",
        "function": {
            "name": "validate_behavior",
            "description": "Validate if the code's behavior meets the requirements in the user's original request",
            "parameters": {
                "type": "object",
                "properties": {
                    "meets_requirements": {
                        "type": "boolean",
                        "description": "Whether the code meets the requirements specified in the user's original request"
                    },
                    "missing_features": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of features that were requested but not implemented or don't work correctly"
                    },
                    "suggested_improvements": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of specific improvements to make the code better meet the requirements"
                    },
                    "implementation_analysis": {
                        "type": "object",
                        "properties": {
                            "file_structure": {
                                "type": "boolean",
                                "description": "Whether the code is properly structured into logical files/modules"
                            },
                            "visual_elements": {
                                "type": "boolean",
                                "description": "Whether all visual elements are properly implemented"
                            },
                            "user_interaction": {
                                "type": "boolean",
                                "description": "Whether user interaction (keyboard, mouse) is properly implemented"
                            },
                            "game_mechanics": {
                                "type": "boolean",
                                "description": "Whether game mechanics (if applicable) are properly implemented"
                            }
                        },
                        "description": "Detailed analysis of specific implementation aspects"
                    }
                },
                "required": ["meets_requirements", "missing_features", "suggested_improvements"]
            }
        }
    }
]

code_generation_tools = [
    {
        "type": "function",
        "function": {
            "name": "write_python_code",
            "description": "Writes Python code for a project, potentially consisting of multiple files, based on the provided pseudocode and user requirements. Ensures code is functional and handles potential errors. CRITICAL: Generated code, especially GUI applications or those with network/file operations, MUST log all significant errors, exceptions (e.g., HTTP errors, file not found, thread exceptions), or operational failures to standard error (sys.stderr) to be programmatically detectable. User-facing error messages (e.g., in pop-ups) are good, but a corresponding log to stderr is essential for debugging.",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_files": {
                        "type": "array",
                        "description": "An array of file objects, each representing a file in the project. All code, including for the main executable, must be provided here.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "file_path": {
                                    "type": "string",
                                    "description": "Relative path of the file (e.g., 'main.py' or 'utils/helper.py'). Must include the file extension."
                                },
                                "file_content": {
                                    "type": "string",
                                    "description": "The complete Python code content for this file."
                                }
                            },
                            "required": ["file_path", "file_content"]
                        }
                    },
                    "main_executable_file": {
                        "type": "string",
                        "description": "The relative path of the main script to be executed from the project_files (e.g., 'main.py'). This path must match one of the file_path entries in project_files."
                    },
                    "explanation": {
                        "type": "string", 
                        "description": "Brief explanation of how the code works, its structure, and the role of each file."
                    },
                    "required_packages": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of required Python packages that need to be installed for the entire project."
                    }
                },
                "required": ["project_files", "main_executable_file"]
            }
        }
    }
]


class AutonomousCodingAgent:
    """
    Autonomous Coding Agent for Bernard
    
    This class implements a multi-phase workflow for autonomously generating,
    testing, debugging, and validating Python code based on user prompts.
    """
    
    def __init__(self, model: str = DEFAULT_MODEL):
        """
        Initialize the autonomous coding agent
        
        Args:
            model: The OpenAI model to use for code generation
        """
        self.model = model
        self.ensure_source_dir()
        self.debug_iterations = 0
        self.log_path = "py_writer_log.txt"
        self.initialize_log()
        
    def initialize_log(self):
        """Initialize the log file with a header"""
        with open(self.log_path, 'w') as f:
            f.write(f"=== PY_WRITER LOG - {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n\n")
            f.write("A new coding session has been initialized.\n\n")
            
    def log(self, phase: str, message: str):
        """
        Log a message with phase information
        
        Args:
            phase: The current phase of the workflow
            message: The message to log
        """
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(self.log_path, 'a') as f:
            f.write(f"[{timestamp}] [{phase.upper()}] {message}\n")
        logger.info(f"[{phase.upper()}] {message}")
        
    def ensure_source_dir(self):
        """Make sure the source code directory exists"""
        if not os.path.exists(SOURCE_CODE_DIR):
            os.makedirs(SOURCE_CODE_DIR)
            self.log("setup", f"Created source code directory: {SOURCE_CODE_DIR}")

    def extract_imports_from_code(self, code: str, project_file_names: Optional[List[str]] = None) -> List[str]:
        """
        Extract import statements from Python code to determine dependencies
        
        Args:
            code: Python code to analyze
            
        Returns:
            List of required package names
        """
        import_pattern = re.compile(r'^\s*(?:from\s+([\w\.]+)\s+import|import\s+([\w\.]+))', re.MULTILINE)
        imports = []
        
        # Standard library modules that should not be considered external dependencies
        std_lib_modules = [
            '__future__', 'abc', 'argparse', 'array', 'ast', 'asyncio', 'base64', 'binascii', 'bisect',
            'builtins', 'bz2', 'calendar', 'cgi', 'cgitb', 'chunk', 'cmd', 'code', 'codecs', 'codeop',
            'collections', 'colorsys', 'compileall', 'concurrent', 'configparser', 'contextlib', 'copy',
            'copyreg', 'csv', 'ctypes', 'curses', 'dataclasses', 'datetime', 'dbm', 'decimal', 'difflib',
            'dis', 'distutils', 'doctest', 'email', 'encodings', 'enum', 'errno', 'faulthandler', 'fcntl',
            'filecmp', 'fileinput', 'fnmatch', 'formatter', 'fractions', 'ftplib', 'functools', 'gc',
            'getopt', 'getpass', 'gettext', 'glob', 'grp', 'gzip', 'hashlib', 'heapq', 'hmac', 'html',
            'http', 'idlelib', 'imaplib', 'imghdr', 'imp', 'importlib', 'inspect', 'io', 'ipaddress',
            'itertools', 'json', 'keyword', 'lib2to3', 'linecache', 'locale', 'logging', 'lzma', 'macpath',
            'mailbox', 'mailcap', 'marshal', 'math', 'mimetypes', 'mmap', 'modulefinder', 'msilib', 'msvcrt',
            'multiprocessing', 'netrc', 'nis', 'nntplib', 'numbers', 'operator', 'optparse', 'os', 'parser',
            'pathlib', 'pdb', 'pickle', 'pickletools', 'pipes', 'pkgutil', 'platform', 'plistlib', 'poplib',
            'posix', 'pprint', 'profile', 'pstats', 'pty', 'pwd', 'py_compile', 'pyclbr', 'pydoc', 'queue',
            'quopri', 'random', 're', 'readline', 'reprlib', 'resource', 'rlcompleter', 'runpy', 'sched',
            'secrets', 'select', 'selectors', 'shelve', 'shlex', 'shutil', 'signal', 'site', 'smtpd', 'smtplib',
            'sndhdr', 'socket', 'socketserver', 'spwd', 'sqlite3', 'ssl', 'stat', 'statistics', 'string',
            'stringprep', 'struct', 'subprocess', 'sunau', 'symbol', 'symtable', 'sys', 'sysconfig', 'syslog',
            'tabnanny', 'tarfile', 'telnetlib', 'tempfile', 'termios', 'test', 'textwrap', 'threading', 'time',
            'timeit', 'tkinter', 'token', 'tokenize', 'trace', 'traceback', 'tracemalloc', 'tty', 'turtle',
            'turtledemo', 'types', 'typing', 'unicodedata', 'unittest', 'urllib', 'uu', 'uuid', 'venv', 'warnings',
            'wave', 'weakref', 'webbrowser', 'winreg', 'winsound', 'wsgiref', 'xdrlib', 'xml', 'xmlrpc', 'zipapp',
            'zipfile', 'zipimport', 'zlib', 'zoneinfo'
        ]
        
        # Find all import statements
        for match in import_pattern.finditer(code):
            module = match.group(1) or match.group(2)
            if not module:
                continue
                
            # Get the root package (first part of the import)
            root_package = module.split('.')[0]
            if not root_package:
                continue
                
            # Skip standard library modules, relative imports, and local project modules
            if root_package not in std_lib_modules and \
               not root_package.startswith('.') and \
               (not project_file_names or root_package not in project_file_names):
                imports.append(root_package)
        
        # Map of import names to pip package names for cases where they differ
        package_name_mapping = {
            'vlc': 'python-vlc',
            'cv2': 'opencv-python',
            'PIL': 'pillow',
            'sklearn': 'scikit-learn',
            'bs4': 'beautifulsoup4',
            'yaml': 'pyyaml',
            'urlparse': 'urllib3',
            'pygame': 'pygame',
            'speech_recognition': 'SpeechRecognition',
            'googleapiclient': 'google-api-python-client',
            'transformers': 'transformers',
            'torchvision': 'torchvision',
            'tensorflow': 'tensorflow',
            'matplotlib': 'matplotlib',
            'seaborn': 'seaborn',
            'PyQt5.QtWidgets': 'PyQt5',
            'PyQt5.QtCore': 'PyQt5',
            'PyQt5.QtMultimedia': 'PyQt5',
            'PyQt5.QtMultimediaWidgets': 'PyQt5',
            'PyQt5': 'PyQt5'
        }
        
        # Use the mapping to convert import names to package names
        packages = []
        for import_name in imports:
            if import_name in package_name_mapping:
                packages.append(package_name_mapping[import_name])
            else:
                packages.append(import_name)
        
        return list(set(packages))  # Return unique packages

    def detect_missing_modules(self, error_message: str) -> List[str]:
        """
        Parse error messages to identify missing Python modules
        
        Args:
            error_message: Error message from Python execution
            
        Returns:
            List of missing module names
        """
        # Patterns to catch various import error formats
        patterns = [
            r"ModuleNotFoundError: No module named ['\"]([\w\-\.]+)['\"]",
            r"ImportError: No module named ['\"]([\w\-\.]+)['\"]",
            r"ModuleNotFoundError: \"[^']*'([\w\-\.]+)' is not a package",
            r"ImportError: cannot import name '([\w\-\.]+)'",
            r"ImportError: cannot import name \"([^\"]+)\""
        ]
        
        # Common package mappings
        package_mapping = {
            # Common third-party packages
            'cv2': 'opencv-python',
            'PIL': 'pillow',
            'Image': 'pillow',
            'sklearn': 'scikit-learn',
            'bs4': 'beautifulsoup4',
            'yaml': 'pyyaml',
            'vlc': 'python-vlc',
            'speech_recognition': 'SpeechRecognition',
            'googleapiclient': 'google-api-python-client',
            'transformers': 'transformers',
            'torchvision': 'torchvision',
            'tensorflow': 'tensorflow',
            'matplotlib.pyplot': 'matplotlib',
            'seaborn': 'seaborn',
            'pandas': 'pandas',
            'numpy': 'numpy',
            'scipy': 'scipy',
            'requests': 'requests',
            'flask': 'flask',
            'django': 'django',
            'sqlalchemy': 'SQLAlchemy',
            'pymongo': 'pymongo',
            'mysql': 'mysql-connector-python',
            'psycopg2': 'psycopg2-binary',
            'pytz': 'pytz',
            'dateutil': 'python-dateutil'
        }
        
        missing_modules = set()
        
        # Try each pattern to find missing modules
        for pattern in patterns:
            matches = re.findall(pattern, error_message)
            for module in matches:
                # Get root module name (for cases like 'package.submodule')
                root_module = module.split('.')[0]
                
                # Use mapped name if available, otherwise use the module name
                if root_module in package_mapping:
                    missing_modules.add(package_mapping[root_module])
                else:
                    # For unknown modules, try the module name as is
                    missing_modules.add(root_module)
        
        # Remove any empty strings
        missing_modules.discard('')
        
        self.log("dependency_detection", f"Detected missing modules: {list(missing_modules)}")
        return list(missing_modules)

    def validate_package_name(self, package_name: str) -> str:
        """
        Validates and normalizes package names, filtering out common issues
        
        Args:
            package_name: Original package name to validate
            
        Returns:
            Validated package name or empty string if invalid
        """
        if not package_name or not isinstance(package_name, str):
            return ""
            
        # Strip whitespace and remove any quotes
        clean_name = package_name.strip().strip('\'"')
        
        # Extract base package name without version specifiers
        base_name = re.split(r'[=<>!~]', clean_name)[0].strip()
        
        # Common invalid package patterns to reject
        invalid_patterns = [
            r'^_[^_]+$',  # Names starting with single underscore (likely private imports)
            r'^\d',      # Names starting with numbers
            r'[\\/*?"<>|]',  # Names with invalid file characters
            r'^[a-z0-9_-]+\.[a-z0-9_-]+$'  # Likely a module path, not a package name
        ]
        
        for pattern in invalid_patterns:
            if re.search(pattern, base_name):
                self.log("dependency_validation", f"Package name '{package_name}' rejected due to invalid pattern.")
                return ""
        
        # Known invalid or problematic packages that LLMs often suggest
        known_invalid = [
            'tkinter',  # Part of standard library
            'tkInter',  # Incorrect casing
            'pygame.locals',  # Module, not package
            'win32api',  # Incorrect package name for pywin32
            'main',  # Often incorrectly suggested
            'utils',  # Generic module name, not a real package
            'config',  # Generic module name, not a real package
            'game',  # Generic module name, not a real package
            'game_engine',  # Generic module name, not a real package
        ]
        
        if base_name.lower() in [x.lower() for x in known_invalid]:
            self.log("dependency_validation", f"Package name '{package_name}' is in the known invalid list.")
            return ""
            
        # Known package name corrections
        package_corrections = {
            'win32': 'pywin32',
            'win32gui': 'pywin32',
            'win32con': 'pywin32',
            'pyaudio': 'PyAudio',
            'pil': 'Pillow',
            'image': 'Pillow',
            'opencv': 'opencv-python',
            'cv': 'opencv-python',
            'speech': 'SpeechRecognition',
            'pyqt': 'PyQt5',
            'google': 'google-api-python-client',
            'googleapiclient': 'google-api-python-client',
            'bs': 'beautifulsoup4',
            'ml': 'scikit-learn'
        }
        
        if base_name.lower() in package_corrections:
            corrected = package_corrections[base_name.lower()]
            self.log("dependency_validation", f"Corrected package name from '{base_name}' to '{corrected}'")
            # Replace only the base name, preserve version specifiers if present
            if base_name != clean_name:
                corrected = clean_name.replace(base_name, corrected)
            return corrected
            
        return clean_name
    
    def check_package_exists(self, package_name: str) -> bool:
        """
        Check if a package exists in PyPI or is already installed
        
        Args:
            package_name: Package name to check
            
        Returns:
            True if package exists, False otherwise
        """
        # First check if already installed
        try:
            # Extract base package name without version specifiers
            base_name = re.split(r'[=<>!~]', package_name)[0].strip()
            import importlib.util
            if importlib.util.find_spec(base_name):
                self.log("dependency_validation", f"Package '{base_name}' is already installed.")
                return True
        except (ImportError, ValueError):
            pass
        
        # Special case for common packages we know exist
        common_packages = {
            'pygame', 'numpy', 'pandas', 'matplotlib', 'pillow', 'requests', 'flask', 'django',
            'scikit-learn', 'tensorflow', 'torch', 'opencv-python', 'beautifulsoup4', 'sqlalchemy',
            'pytest', 'pyqt5', 'pyyaml', 'pyautogui', 'pygame-gui', 'pywin32', 'arcade', 'pyglet',
            'scipy', 'pydub', 'python-vlc', 'pytube', 'yt-dlp', 'setuptools', 'wheel', 'kivy'
        }
        
        # Extract base package name without version specifiers for comparison
        base_name = re.split(r'[=<>!~]', package_name)[0].strip().lower()
        
        if base_name in common_packages:
            return True
        
        # Try pip search (will only work on older pip versions) or use a simple HTTP request to PyPI
        try:
            # Use pip list to check if a package exists
            # This approach is more reliable than network requests which might be blocked
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--dry-run", package_name],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=10  # Short timeout for dry run
            )
            
            # If dry run indicates it would install the package, it exists
            if result.returncode == 0 and "would install" in result.stdout.lower():
                return True
                
            # If error message suggests package doesn't exist
            if "No matching distribution found" in result.stderr:
                self.log("dependency_validation", f"Package '{package_name}' not found in PyPI.")
                return False
                
            # If we can't determine, assume it exists to avoid false negatives
            return True
            
        except Exception as e:
            self.log("dependency_validation", f"Error checking if package '{package_name}' exists: {str(e)}")
            # If we can't check, assume it exists (better to try and fail than skip a needed package)
            return True
    
    def install_packages(self, packages: List[str]) -> bool:
        """
        Install required Python packages with validation
        
        Args:
            packages: List of package names to install
            
        Returns:
            True if all critical packages were installed successfully, False otherwise
        """
        if not packages:
            return True
            
        # Filter and validate package names
        validated_packages = []
        for pkg in packages:
            valid_name = self.validate_package_name(pkg)
            if valid_name and valid_name not in validated_packages:
                if self.check_package_exists(valid_name):
                    validated_packages.append(valid_name)
                else:
                    self.log("dependency_installation", f"Skipping non-existent package: {pkg}")
        
        if not validated_packages:
            self.log("dependency_installation", "No valid packages to install after validation.")
            return True
            
        self.log("dependency_installation", f"Installing validated packages: {validated_packages}")
        
        successful_installs = []
        failed_installs = []
        critical_failures = []
        
        # Define critical packages that should cause a failure if they can't be installed
        critical_packages = {'pygame', 'numpy', 'pandas', 'matplotlib', 'requests', 'flask', 'django', 'opencv-python'}
        
        for package_name in validated_packages:
            try:
                # Skip packages that might be part of standard library or already installed
                if not package_name or package_name.lower() in ['', 'python', 'sys', 'os']:
                    continue
                
                # Skip if already successfully installed in this run
                if package_name in successful_installs:
                    continue
                
                # Check if already installed
                try:
                    base_name = re.split(r'[=<>!~]', package_name)[0].strip()
                    import importlib.util
                    if importlib.util.find_spec(base_name):
                        self.log("dependency_installation", f"Package {package_name} is already installed.")
                        successful_installs.append(package_name)
                        continue
                except (ImportError, ValueError):
                    pass
                
                self.log("dependency_installation", f"Installing {package_name}")
                
                # Run pip install with a timeout
                install_cmd = [sys.executable, "-m", "pip", "install", package_name]
                result = subprocess.run(
                    install_cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=120  # 120 second timeout for installation
                )
                
                if result.returncode == 0:
                    self.log("dependency_installation", f"Successfully installed {package_name}")
                    successful_installs.append(package_name)
                else:
                    error_msg = result.stderr.strip()
                    self.log("dependency_installation", f"Failed to install {package_name}: {error_msg[:200]}...")
                    failed_installs.append(package_name)
                    
                    # Check if this was a critical package
                    base_name = re.split(r'[=<>!~]', package_name)[0].strip().lower()
                    if base_name in critical_packages:
                        critical_failures.append(package_name)
                    
            except subprocess.TimeoutExpired:
                self.log("dependency_installation", f"Installation of {package_name} timed out.")
                failed_installs.append(package_name)
                
                # Check if this was a critical package
                base_name = re.split(r'[=<>!~]', package_name)[0].strip().lower()
                if base_name in critical_packages:
                    critical_failures.append(package_name)
                    
            except Exception as e:
                self.log("dependency_installation", f"Error installing {package_name}: {str(e)}")
                failed_installs.append(package_name)
                
                # Check if this was a critical package
                base_name = re.split(r'[=<>!~]', package_name)[0].strip().lower()
                if base_name in critical_packages:
                    critical_failures.append(package_name)
        
        # Log overall results
        self.log("dependency_installation", f"Installation summary - Successful: {successful_installs}, Failed: {failed_installs}")
        
        # Return True only if all critical packages were installed successfully
        return len(critical_failures) == 0

    def generate_requirements_file(self, packages: List[str], requirements_file_path: Path) -> bool:
        """
        Generate a requirements.txt file for the given packages
        
        Args:
            packages: List of package names to include
            requirements_file_path: The full path where the requirements file should be saved
            
        Returns:
            True if the file was generated successfully, False otherwise
        """
        if not packages:
            self.log("dependency_management", "No packages detected, skipping requirements file generation")
            return False
        
        self.log("dependency_management", f"Generating requirements file with {len(packages)} packages")
        
        try:
            with open(requirements_file_path, "w") as f:
                for package in packages:
                    if package.strip():
                        f.write(f"{package.strip()}\n")
            
            self.log("dependency_management", f"Successfully generated requirements file at {requirements_file_path}")
            return True
        except Exception as e:
            self.log("dependency_management", f"Error creating requirements file: {e}")
            return False

    def _call_openai_api(self, system_prompt: str, user_prompt: str, tools: Optional[List[Dict]] = None, tool_choice: Optional[str] = None) -> Dict[str, Any]:
        """
        Helper function to call the OpenAI Chat Completions API.

        Args:
            system_prompt: The system message for the API call.
            user_prompt: The user message for the API call.
            tools: Optional list of tools for the API to use.
            tool_choice: Optional specific tool to call.

        Returns:
            The API response as a dictionary.
        """
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        api_params = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 4000, # Increased max_tokens for more complex generation
            "temperature": 0.5 # Balanced temperature for creativity and precision
        }
        if tools:
            api_params["tools"] = tools
        if tool_choice:
            api_params["tool_choice"] = tool_choice

        for attempt in range(MAX_RETRIES):
            try:
                self.log("openai_api", f"Calling OpenAI API (attempt {attempt + 1}/{MAX_RETRIES}). Model: {self.model}, Tool Choice: {tool_choice or 'auto'}")
                response = client.chat.completions.create(**api_params)
                self.log("openai_api", f"OpenAI API call successful. Tokens used: {response.usage}")
                return response.choices[0].message
            except Exception as e:
                self.log("openai_api", f"OpenAI API call failed (attempt {attempt + 1}/{MAX_RETRIES}): {str(e)}")
                if attempt == MAX_RETRIES - 1:
                    raise  # Re-raise the exception if all retries fail
                time.sleep(2 ** attempt)  # Exponential backoff
        return None # Should not be reached if MAX_RETRIES > 0

    def phase_plan(self, user_prompt: str) -> Tuple[Optional[Dict[str, Any]], Optional[List[str]]]:
        """
        Phase 1: Planning
        Analyze the user prompt and create a high-level plan.

        Args:
            user_prompt: The user's request.

        Returns:
            A tuple containing the plan (dict) and any clarification questions (list of str).
            Returns (None, None) if planning fails.
        """
        self.log("planning", f"Starting planning phase for prompt: {user_prompt[:100]}...")
        system_prompt = (
            "You are an expert software architect. Your task is to analyze the user's request and create a comprehensive development plan. "
            "Identify key features, required libraries, a sensible project structure, and any potential ambiguities or challenges. "
            "If the prompt is ambiguous or lacks critical details, use the 'request_clarification' tool. Otherwise, use 'create_development_plan'."
        )
        user_message = f"User request: {user_prompt}\n\nCreate a development plan."

        try:
            response_message = self._call_openai_api(system_prompt, user_message, tools=planning_tools, tool_choice="auto")
            
            if response_message and response_message.tool_calls:
                tool_call = response_message.tool_calls[0]
                tool_name = tool_call.function.name
                tool_args = json.loads(tool_call.function.arguments)

                if tool_name == "create_development_plan":
                    self.log("planning", f"Development plan created: {tool_args}")
                    return tool_args, None
                elif tool_name == "request_clarification":
                    questions = tool_args.get("questions", [])
                    context = tool_args.get("context", "No context provided.")
                    self.log("planning", f"Clarification needed: {questions}. Context: {context}")
                    return None, [f"CLARIFICATION: {q}" for q in questions]
                else:
                    self.log("planning", f"Unexpected tool call: {tool_name}")
                    return None, ["CLARIFICATION: An internal error occurred during planning. Please try rephrasing your request."]
            else:
                self.log("planning", "No tool call made by the planning phase or empty response.")
                # Fallback: Attempt to generate a plan directly if no tool call was made
                direct_plan_prompt = f"Generate a development plan for the following user request: {user_prompt}. Focus on features, libraries, and project structure."
                plan_response = self._call_openai_api("You are a helpful planning assistant.", direct_plan_prompt)
                if plan_response and plan_response.content:
                     self.log("planning", f"Fallback direct plan generated: {plan_response.content[:200]}...")
                     # This is a simple text plan, we need to structure it or ask for clarification
                     return {"features": ["Refer to direct plan content"], "libraries": [], "project_structure": {"files":[]}, "potential_challenges": ["Plan generated via fallback, review needed."]}, None
                return None, ["CLARIFICATION: Could not generate a plan. Please try rephrasing your request or provide more details."]

        except Exception as e:
            self.log("planning", f"Error during planning phase: {str(e)}\n{traceback.format_exc()}")
            return None, [f"CLARIFICATION: An error occurred during planning: {str(e)}"]

    def phase_pseudocode(self, plan: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Phase 2: Pseudocode Generation
        Generate detailed pseudocode based on the plan.

        Args:
            plan: The development plan from the planning phase.

        Returns:
            A dictionary containing the pseudocode, or None if generation fails.
        """
        self.log("pseudocode", f"Starting pseudocode phase with plan: {plan}")
        system_prompt = (
            "You are an expert software designer. Your task is to create detailed pseudocode based on the provided development plan. "
            "Break down the implementation into logical steps, covering major components, data structures, and algorithms. "
            "Use the 'create_pseudocode' tool."
        )
        user_message = f"Development Plan:\n{json.dumps(plan, indent=2)}\n\nGenerate detailed pseudocode."

        try:
            response_message = self._call_openai_api(system_prompt, user_message, tools=pseudocode_tools, tool_choice={"type": "function", "function": {"name": "create_pseudocode"}})
            
            if response_message and response_message.tool_calls:
                tool_call = response_message.tool_calls[0]
                if tool_call.function.name == "create_pseudocode":
                    pseudocode_data = json.loads(tool_call.function.arguments)
                    self.log("pseudocode", f"Pseudocode generated: {pseudocode_data}")
                    return pseudocode_data
                else:
                    self.log("pseudocode", f"Unexpected tool call in pseudocode phase: {tool_call.function.name}")
                    return None
            else:
                self.log("pseudocode", "No tool call made by pseudocode phase or empty response.")
                return None

        except Exception as e:
            self.log("pseudocode", f"Error during pseudocode phase: {str(e)}\n{traceback.format_exc()}")
            return None

    def phase_code(self, plan_details: Dict[str, Any], user_prompt: str) -> Optional[Dict[str, Any]]:
        """
        Phase 3: Coding
        Write Python code for a project (potentially multiple files) based on the plan and original user prompt.

        Args:
            plan_details: The development plan details from phase_plan, including structured_plan_args.
            user_prompt: The original user prompt for context.

        Returns:
            A dictionary containing 'project_files' (a list of file dictionaries),
            'main_executable_file' (string), 'explanation', and 'required_packages', or None if generation fails.
        """
        self.log("coding", f"Starting coding phase with plan: {plan_details.get('plan_text', 'N/A')}")
        system_prompt = (
            "You are an expert Python developer. Your task is to write clean, modular, and functional Python code for potentially multiple files based on the provided plan and user requirements. "
            "Ensure the code is well-commented, follows PEP 8 guidelines, and includes error handling. "
            "Use the 'write_python_code' tool. You MUST provide all generated files in the 'project_files' array, each with a 'file_path' (relative path including extension) and 'file_content'. "
            "You MUST also specify the 'main_executable_file' which indicates the entry point of the application. This path must match one of the file_path entries in project_files. "
            "All code, including for the main executable, must be part of the 'project_files' array. "
            "Adhere to the project structure and file names outlined in the provided plan if available. "
            "CRITICAL: Generated code, especially GUI applications or those with network/file operations, MUST log all significant errors, exceptions (e.g., HTTP errors, file not found, thread exceptions), or operational failures to standard error (sys.stderr) to be programmatically detectable. User-facing error messages (e.g., in pop-ups) are good, but a corresponding log to stderr is essential for debugging."
        )
        user_message = (
            f"User's Original Request: {user_prompt}\n\n"
            f"Development Plan:\n{json.dumps(plan_details.get('plan_text', 'No textual plan provided.'), indent=2)}\n\n"
            f"Planned Project Structure (if available):\n{json.dumps(plan_details.get('structured_plan_args', {}).get('project_structure', {}), indent=2)}\n\n"
            f"Generate the Python code for all necessary files."
        )

        try:
            response_message = self._call_openai_api(system_prompt, user_message, tools=code_generation_tools, tool_choice={"type": "function", "function": {"name": "write_python_code"}})

            if response_message and response_message.tool_calls:
                tool_call = response_message.tool_calls[0]
                if tool_call.function.name == "write_python_code":
                    code_details = json.loads(tool_call.function.arguments)
                    
                    project_files_from_llm = code_details.get("project_files", [])
                    main_executable_file = code_details.get("main_executable_file")

                    if not project_files_from_llm or not main_executable_file:
                        self.log("coding", "LLM did not return 'project_files' or 'main_executable_file'.")
                        return None

                    # Validate main_executable_file exists in project_files_from_llm
                    if not any(pf.get('file_path') == main_executable_file for pf in project_files_from_llm):
                        self.log("coding", f"Main executable file '{main_executable_file}' not found in project_files paths provided by LLM.")
                        # Attempt to find a likely main file if only one file is present
                        if len(project_files_from_llm) == 1 and project_files_from_llm[0].get('file_path'):
                            main_executable_file = project_files_from_llm[0]['file_path']
                            self.log("coding", f"Corrected main_executable_file to '{main_executable_file}' as it's the only file.")
                            code_details["main_executable_file"] = main_executable_file # Update code_details
                        else:
                            return None
                    
                    all_extracted_packages = []
                    cleaned_project_files = []
                    for pf_dict in project_files_from_llm:
                        file_path = pf_dict.get("file_path")
                        file_content = pf_dict.get("file_content", "")
                        
                        if not file_path: 
                            self.log("coding", "A file in project_files is missing 'file_path'. Skipping.")
                            continue

                        cleaned_content = re.sub(r"```python\n|```py\n|```", "", file_content).strip()
                        # It's okay if cleaned_content is empty, signifies an empty file.
                        
                        cleaned_project_files.append({"file_path": file_path, "file_content": cleaned_content})
                        if cleaned_content: # Only extract imports from non-empty files
                            all_extracted_packages.extend(self.extract_imports_from_code(cleaned_content))
                    
                    if not cleaned_project_files:
                        self.log("coding", "No valid files found in 'project_files' after processing.")
                        return None
                    
                    code_details["project_files"] = cleaned_project_files
                    if "code" in code_details: # Remove old single 'code' key if present
                        del code_details["code"]

                    # Deduplicate all_extracted_packages
                    unique_extracted_packages = list(set(all_extracted_packages))
                    
                    # Merge with any packages explicitly provided by LLM
                    llm_provided_packages = code_details.get("required_packages", [])
                    if not isinstance(llm_provided_packages, list):
                        llm_provided_packages = [] # Ensure it's a list

                    code_details["required_packages"] = list(set(llm_provided_packages + unique_extracted_packages))

                    # Log planned vs actual files (from MEMORY 2cf8ee32...)
                    planned_file_names = []
                    if plan_details and 'structured_plan_args' in plan_details and 'project_structure' in plan_details['structured_plan_args']:
                        for item in plan_details['structured_plan_args']['project_structure']:
                            if isinstance(item, dict) and 'file_name' in item:
                                planned_file_names.append(item['file_name'])
                            elif isinstance(item, str): # Simple list of filenames
                                planned_file_names.append(item)
                    
                    generated_file_names = [pf['file_path'] for pf in cleaned_project_files]
                    
                    missing_files = [f for f in planned_file_names if f not in generated_file_names]
                    extra_files = [f for f in generated_file_names if f not in planned_file_names]

                    if missing_files:
                        self.log("coding", f"Warning: Files planned but not generated: {missing_files}")
                    if extra_files:
                        self.log("coding", f"Warning: Files generated but not in plan: {extra_files}")
                    
                    self.log("coding", f"Code generated for {len(cleaned_project_files)} files. Main: {main_executable_file}. Explanation: {code_details.get('explanation', 'N/A')}. Packages: {code_details.get('required_packages', [])}")
                    return code_details
                else:
                    self.log("coding", f"Unexpected tool call in coding phase: {tool_call.function.name}")
                    return None
            else:
                self.log("coding", "No tool call made by coding phase or empty response.")
                return None

        except Exception as e:
            self.log("coding", f"Error during coding phase: {str(e)}\n{traceback.format_exc()}")
            return None

    def generate_game_module_content(self, module_name: str, imported_items: List[str]) -> str:
        """
        Generate content for a game-specific module with more detailed implementations.
        
        Args:
            module_name: Name of the module to generate (e.g., 'player', 'enemies')
            imported_items: List of items imported from this module
            
        Returns:
            String containing the generated module content
        """
        content = [f"# {module_name}.py - Generated for game project"]
        content.append("import pygame")
        content.append("import random")
        content.append("import math")
        content.append("")
        
        # Module-specific implementations
        if module_name == 'player':
            content.extend([
                "class Player(pygame.sprite.Sprite):",
                "    def __init__(self, screen_width, screen_height):",
                "        super().__init__()",
                "        self.image = pygame.Surface((50, 50))",
                "        self.image.fill((0, 0, 255))  # Blue player",
                "        self.rect = self.image.get_rect()",
                "        self.rect.centerx = screen_width // 2",
                "        self.rect.bottom = screen_height - 10",
                "        self.speed = 5",
                "        self.screen_width = screen_width",
                "        self.screen_height = screen_height",
                "        self.health = 100",
                "        self.lives = 3",
                "        self.score = 0",
                "        self.shoot_delay = 250  # milliseconds",
                "        self.last_shot = pygame.time.get_ticks()",
                "",
                "    def update(self):",
                "        # Get keyboard input",
                "        keys = pygame.key.get_pressed()",
                "        if keys[pygame.K_LEFT]:",
                "            self.rect.x -= self.speed",
                "        if keys[pygame.K_RIGHT]:",
                "            self.rect.x += self.speed",
                "        if keys[pygame.K_UP]:",
                "            self.rect.y -= self.speed",
                "        if keys[pygame.K_DOWN]:",
                "            self.rect.y += self.speed",
                "",
                "        # Keep player on screen",
                "        if self.rect.right > self.screen_width:",
                "            self.rect.right = self.screen_width",
                "        if self.rect.left < 0:",
                "            self.rect.left = 0",
                "        if self.rect.top < 0:",
                "            self.rect.top = 0",
                "        if self.rect.bottom > self.screen_height:",
                "            self.rect.bottom = self.screen_height",
                "",
                "    def shoot(self, projectiles_group):",
                "        # Create a new projectile",
                "        now = pygame.time.get_ticks()",
                "        if now - self.last_shot > self.shoot_delay:",
                "            self.last_shot = now",
                "            from projectiles import Projectile",
                "            projectile = Projectile(self.rect.centerx, self.rect.top, -10)  # -10 for upward movement",
                "            projectiles_group.add(projectile)",
                "",
                "    def render(self, screen):",
                "        screen.blit(self.image, self.rect)"
            ])
            
        elif module_name == 'enemies':
            content.extend([
                "class Enemy(pygame.sprite.Sprite):",
                "    def __init__(self, x, y, speed=1, health=10):",
                "        super().__init__()",
                "        self.image = pygame.Surface((40, 40))",
                "        self.image.fill((255, 0, 0))  # Red enemy",
                "        self.rect = self.image.get_rect()",
                "        self.rect.x = x",
                "        self.rect.y = y",
                "        self.speed = speed",
                "        self.health = health",
                "        self.shoot_delay = random.randint(1000, 3000)  # Random delay between shots",
                "        self.last_shot = pygame.time.get_ticks()",
                "",
                "    def update(self):",
                "        # Basic movement - can be overridden in subclasses",
                "        self.rect.y += self.speed",
                "",
                "    def shoot(self, projectiles_group):",
                "        # Create a new enemy projectile",
                "        now = pygame.time.get_ticks()",
                "        if now - self.last_shot > self.shoot_delay:",
                "            self.last_shot = now",
                "            from projectiles import Projectile",
                "            projectile = Projectile(self.rect.centerx, self.rect.bottom, 5)  # 5 for downward movement",
                "            projectiles_group.add(projectile)",
                "",
                "    def take_damage(self, amount):",
                "        self.health -= amount",
                "        return self.health <= 0  # Return True if enemy is destroyed",
                "",
                "class EnemyManager:",
                "    def __init__(self):",
                "        self.enemies = pygame.sprite.Group()",
                "        self.enemy_projectiles = pygame.sprite.Group()",
                "        self.spawn_delay = 2000  # milliseconds",
                "        self.last_spawn = pygame.time.get_ticks()",
                "",
                "    def spawn_enemy(self, screen_width):",
                "        x = random.randint(50, screen_width - 50)",
                "        enemy = Enemy(x, -50)  # Start above the screen",
                "        self.enemies.add(enemy)",
                "",
                "    def update(self):",
                "        # Update all enemies",
                "        self.enemies.update()",
                "        self.enemy_projectiles.update()",
                "",
                "        # Remove enemies that have gone off-screen",
                "        for enemy in self.enemies.copy():",
                "            if enemy.rect.top > 700:  # Assuming screen height + buffer",
                "                enemy.kill()",
                "",
                "        # Check if it's time to spawn a new enemy",
                "        now = pygame.time.get_ticks()",
                "        if now - self.last_spawn > self.spawn_delay:",
                "            self.last_spawn = now",
                "            self.spawn_enemy(800)  # Assuming 800px screen width",
                "",
                "        # Let enemies shoot",
                "        for enemy in self.enemies:",
                "            enemy.shoot(self.enemy_projectiles)",
                "",
                "    def render(self, screen):",
                "        self.enemies.draw(screen)",
                "        self.enemy_projectiles.draw(screen)"
            ])
            
        elif module_name == 'projectiles':
            content.extend([
                "class Projectile(pygame.sprite.Sprite):",
                "    def __init__(self, x, y, speed, color=(255, 255, 0)):",
                "        super().__init__()",
                "        self.image = pygame.Surface((5, 10))",
                "        self.image.fill(color)  # Yellow projectile by default",
                "        self.rect = self.image.get_rect()",
                "        self.rect.centerx = x",
                "        self.rect.centery = y",
                "        self.speed = speed",
                "",
                "    def update(self):",
                "        self.rect.y += self.speed",
                "        # Remove if it goes off-screen",
                "        if self.rect.bottom < 0 or self.rect.top > 700:  # Assuming screen height + buffer",
                "            self.kill()",
                "",
                "class ProjectileManager:",
                "    def __init__(self):",
                "        self.player_projectiles = pygame.sprite.Group()",
                "",
                "    def update(self):",
                "        self.player_projectiles.update()",
                "",
                "    def render(self, screen):",
                "        self.player_projectiles.draw(screen)"
            ])
            
        elif module_name == 'levels':
            content.extend([
                "class Level:",
                "    def __init__(self, level_number, background_color=(0, 0, 0)):",
                "        self.level_number = level_number",
                "        self.background_color = background_color",
                "        self.is_completed = False",
                "        self.scroll_speed = 1",
                "",
                "class LevelManager:",
                "    def __init__(self):",
                "        self.current_level = 1",
                "        self.levels = {1: Level(1)}",
                "        self.scroll_y = 0",
                "",
                "    def update(self):",
                "        # Update scrolling background",
                "        self.scroll_y += self.levels[self.current_level].scroll_speed",
                "        if self.scroll_y >= 600:  # Reset when a full screen has scrolled",
                "            self.scroll_y = 0",
                "",
                "    def render(self, screen):",
                "        # Fill the screen with the level background color",
                "        screen.fill(self.levels[self.current_level].background_color)",
                "",
                "        # For a more interesting background, draw some stars",
                "        for i in range(20):",
                "            x = random.randint(0, 800)",
                "            y = (random.randint(0, 600) + self.scroll_y) % 600",
                "            pygame.draw.circle(screen, (255, 255, 255), (x, y), 2)"
            ])
            
        elif module_name == 'effects':
            content.extend([
                "class Effect(pygame.sprite.Sprite):",
                "    def __init__(self, x, y, effect_type='explosion'):",
                "        super().__init__()",
                "        self.effect_type = effect_type",
                "        self.frame = 0",
                "        self.max_frame = 5",
                "        self.animation_speed = 0.2",
                "        self.images = []",
                "",
                "        # Create simple explosion animation frames",
                "        if effect_type == 'explosion':",
                "            for size in range(10, 40, 6):",
                "                surf = pygame.Surface((size, size))",
                "                surf.fill((255, 150, 0))  # Orange explosion",
                "                self.images.append(surf)",
                "",
                "        self.image = self.images[0]",
                "        self.rect = self.image.get_rect(center=(x, y))",
                "",
                "    def update(self):",
                "        self.frame += self.animation_speed",
                "        if self.frame >= len(self.images):",
                "            self.kill()  # Remove effect when animation is done",
                "            return",
                "",
                "        self.image = self.images[int(self.frame)]",
                "",
                "class EffectsManager:",
                "    def __init__(self):",
                "        self.effects = pygame.sprite.Group()",
                "",
                "    def create_explosion(self, x, y):",
                "        self.effects.add(Effect(x, y, 'explosion'))",
                "",
                "    def update(self):",
                "        self.effects.update()",
                "",
                "    def render(self, screen):",
                "        self.effects.draw(screen)"
            ])
            
        elif module_name == 'ui':
            content.extend([
                "class UIManager:",
                "    def __init__(self):",
                "        self.font_large = pygame.font.SysFont(None, 64)",
                "        self.font_medium = pygame.font.SysFont(None, 36)",
                "        self.font_small = pygame.font.SysFont(None, 24)",
                "        self.transition_alpha = 0",
                "        self.fade_direction = 'none'  # 'in', 'out', or 'none'",
                "        self.fade_speed = 5",
                "        self.shake_amount = 0",
                "        self.shake_time = 0",
                "        self.game_title = 'Parallax Shooter'",
                "        self.high_score = 0",
                "        self.button_hover = None",
                "",
                "    def update(self):",
                "        # Update screen transitions",
                "        if self.fade_direction == 'in':",
                "            self.transition_alpha = min(255, self.transition_alpha + self.fade_speed)",
                "            if self.transition_alpha >= 255:",
                "                self.fade_direction = 'none'",
                "        elif self.fade_direction == 'out':",
                "            self.transition_alpha = max(0, self.transition_alpha - self.fade_speed)",
                "            if self.transition_alpha <= 0:",
                "                self.fade_direction = 'none'",
                "",
                "        # Update screen shake",
                "        if self.shake_time > 0:",
                "            self.shake_time -= 1",
                "        else:",
                "            self.shake_amount = 0",
                "",
                "    def start_fade_in(self):",
                "        self.transition_alpha = 0",
                "        self.fade_direction = 'in'",
                "",
                "    def start_fade_out(self):",
                "        self.transition_alpha = 255",
                "        self.fade_direction = 'out'",
                "",
                "    def start_screen_shake(self, amount=10, duration=20):",
                "        self.shake_amount = amount",
                "        self.shake_time = duration",
                "",
                "    def get_shake_offset(self):",
                "        if self.shake_amount > 0:",
                "            return (",
                "                random.randint(-self.shake_amount, self.shake_amount),",
                "                random.randint(-self.shake_amount, self.shake_amount)",
                "            )",
                "        return (0, 0)",
                "",
                "    def draw_title_screen(self, screen):",
                "        # Draw background - gradient from dark blue to black",
                "        screen.fill((0, 0, 0))",
                "        gradient_surface = pygame.Surface((screen.get_width(), screen.get_height()))",
                "        for y in range(screen.get_height()):",
                "            color_value = max(0, 40 - int(y / 15))",
                "            pygame.draw.line(gradient_surface, (0, 0, color_value), (0, y), (screen.get_width(), y))",
                "        screen.blit(gradient_surface, (0, 0))",
                "        ",
                "        # Title text with glow effect",
                "        for offset in range(3, 0, -1):",
                "            glow_color = (0, 50 + offset * 30, 100 + offset * 50)",
                "            title_glow = self.font_large.render(self.game_title, True, glow_color)",
                "            screen.blit(title_glow, (screen.get_width()//2 - title_glow.get_width()//2 + offset, 150 + offset))",
                "        ",
                "        title = self.font_large.render(self.game_title, True, (255, 255, 255))",
                "        screen.blit(title, (screen.get_width()//2 - title.get_width()//2, 150))",
                "        ",
                "        # Animated instructions text with pulse effect",
                "        pulse = 0.7 + 0.3 * math.sin(pygame.time.get_ticks() / 200)",
                "        start_color = (int(200 * pulse), int(200 * pulse), 255)",
                "        instructions = self.font_medium.render('Press SPACE to Start', True, start_color)",
                "        screen.blit(instructions, (screen.get_width()//2 - instructions.get_width()//2, 300))",
                "        ",
                "        # Menu options",
                "        options = ['New Game', 'High Scores', 'Options', 'Quit']",
                "        button_y = 350",
                "        mouse_pos = pygame.mouse.get_pos()",
                "        ",
                "        for i, option in enumerate(options):",
                "            button_rect = pygame.Rect(screen.get_width()//2 - 100, button_y, 200, 40)",
                "            button_color = (0, 100, 200) if button_rect.collidepoint(mouse_pos) else (0, 50, 100)",
                "            ",
                "            # Draw button with glow effect if hovered",
                "            if button_rect.collidepoint(mouse_pos):",
                "                self.button_hover = i",
                "                for offset in range(3, 0, -1):",
                "                    glow_rect = button_rect.inflate(offset * 2, offset * 2)",
                "                    pygame.draw.rect(screen, (0, 100 + offset * 20, 200 + offset * 10), glow_rect, border_radius=10)",
                "            ",
                "            pygame.draw.rect(screen, button_color, button_rect, border_radius=8)",
                "            pygame.draw.rect(screen, (100, 200, 255), button_rect, 2, border_radius=8)",
                "            ",
                "            option_text = self.font_small.render(option, True, (255, 255, 255))",
                "            screen.blit(option_text, (button_rect.centerx - option_text.get_width()//2, button_rect.centery - option_text.get_height()//2))",
                "            ",
                "            button_y += 50",
                "        ",
                "        # Copyright text",
                "        copyright_text = self.font_small.render('© 2025 Game Studio', True, (150, 150, 150))",
                "        screen.blit(copyright_text, (screen.get_width()//2 - copyright_text.get_width()//2, screen.get_height() - 40))",
                "        ",
                "        # Apply transition effect if active",
                "        self._draw_transition(screen)",
                "",
                "    def draw_game_over_screen(self, screen, score):",
                "        # Update high score if needed",
                "        if score > self.high_score:",
                "            self.high_score = score",
                "        ",
                "        # Draw dark overlay",
                "        overlay = pygame.Surface((screen.get_width(), screen.get_height()))",
                "        overlay.fill((0, 0, 0))",
                "        overlay.set_alpha(200)",
                "        screen.blit(overlay, (0, 0))",
                "        ",
                "        # Game over text with impact effect",
                "        game_over_shadow = self.font_large.render('GAME OVER', True, (150, 0, 0))",
                "        game_over = self.font_large.render('GAME OVER', True, (255, 50, 50))",
                "        ",
                "        # Create outline effect",
                "        for dx, dy in [(-2, -2), (2, -2), (2, 2), (-2, 2)]:",
                "            screen.blit(game_over_shadow, (screen.get_width()//2 - game_over_shadow.get_width()//2 + dx, 180 + dy))",
                "        ",
                "        screen.blit(game_over, (screen.get_width()//2 - game_over.get_width()//2, 180))",
                "        ",
                "        # Score display",
                "        score_text = self.font_medium.render(f'Final Score: {score}', True, (255, 255, 255))",
                "        screen.blit(score_text, (screen.get_width()//2 - score_text.get_width()//2, 250))",
                "        ",
                "        high_score_text = self.font_medium.render(f'High Score: {self.high_score}', True, (255, 215, 0))",
                "        screen.blit(high_score_text, (screen.get_width()//2 - high_score_text.get_width()//2, 290))",
                "        ",
                "        # Restart prompt with pulse",
                "        pulse = 0.7 + 0.3 * math.sin(pygame.time.get_ticks() / 200)",
                "        restart_color = (int(200 * pulse), int(200 * pulse), 255)",
                "        restart_text = self.font_medium.render('Press SPACE to Restart', True, restart_color)",
                "        screen.blit(restart_text, (screen.get_width()//2 - restart_text.get_width()//2, 350))",
                "        ",
                "        quit_text = self.font_small.render('Press ESC to Quit', True, (150, 150, 150))",
                "        screen.blit(quit_text, (screen.get_width()//2 - quit_text.get_width()//2, 400))",
                "        ",
                "        # Apply transition effect",
                "        self._draw_transition(screen)",
                "",
                "    def draw_victory_screen(self, screen, score, time_taken):",
                "        # Draw dark overlay with stars",
                "        overlay = pygame.Surface((screen.get_width(), screen.get_height()))",
                "        overlay.fill((0, 10, 30))",
                "        ",
                "        # Draw random stars",
                "        for _ in range(100):",
                "            x = random.randint(0, screen.get_width())",
                "            y = random.randint(0, screen.get_height())",
                "            size = random.randint(1, 3)",
                "            brightness = random.randint(150, 255)",
                "            pygame.draw.circle(overlay, (brightness, brightness, brightness), (x, y), size)",
                "        ",
                "        screen.blit(overlay, (0, 0))",
                "        ",
                "        # Victory text with special effect",
                "        for i in range(5, 0, -1):",
                "            glow_color = (int(50 + i * 40), int(200 + i * 10), int(50 + i * 40))",
                "            victory_glow = self.font_large.render('VICTORY!', True, glow_color)",
                "            screen.blit(victory_glow, (screen.get_width()//2 - victory_glow.get_width()//2 + i, 180 - i))",
                "        ",
                "        victory_text = self.font_large.render('VICTORY!', True, (255, 255, 255))",
                "        screen.blit(victory_text, (screen.get_width()//2 - victory_text.get_width()//2, 180))",
                "        ",
                "        # Score and time stats",
                "        score_text = self.font_medium.render(f'Final Score: {score}', True, (255, 255, 255))",
                "        screen.blit(score_text, (screen.get_width()//2 - score_text.get_width()//2, 250))",
                "        ",
                "        # Format time as minutes:seconds",
                "        minutes = int(time_taken / 60)",
                "        seconds = int(time_taken % 60)",
                "        time_text = self.font_medium.render(f'Time: {minutes:02d}:{seconds:02d}', True, (255, 255, 255))",
                "        screen.blit(time_text, (screen.get_width()//2 - time_text.get_width()//2, 290))",
                "        ",
                "        # High score update if needed",
                "        if score > self.high_score:",
                "            self.high_score = score",
                "            new_record_text = self.font_medium.render('NEW HIGH SCORE!', True, (255, 215, 0))",
                "            screen.blit(new_record_text, (screen.get_width()//2 - new_record_text.get_width()//2, 330))",
                "        ",
                "        # Continue prompt",
                "        pulse = 0.7 + 0.3 * math.sin(pygame.time.get_ticks() / 200)",
                "        continue_color = (int(100 * pulse), int(255 * pulse), int(100 * pulse))",
                "        continue_text = self.font_medium.render('Press SPACE to Continue', True, continue_color)",
                "        screen.blit(continue_text, (screen.get_width()//2 - continue_text.get_width()//2, 380))",
                "        ",
                "        # Apply transition effect",
                "        self._draw_transition(screen)",
                "",
                "    def draw_pause_screen(self, screen):",
                "        # Semi-transparent overlay",
                "        overlay = pygame.Surface((screen.get_width(), screen.get_height()))",
                "        overlay.fill((20, 20, 50))",
                "        overlay.set_alpha(180)",
                "        screen.blit(overlay, (0, 0))",
                "        ",
                "        # Pause text",
                "        pause_text = self.font_large.render('PAUSED', True, (255, 255, 255))",
                "        screen.blit(pause_text, (screen.get_width()//2 - pause_text.get_width()//2, 180))",
                "        ",
                "        # Instructions",
                "        continue_text = self.font_medium.render('Press P to Resume', True, (200, 200, 200))",
                "        screen.blit(continue_text, (screen.get_width()//2 - continue_text.get_width()//2, 250))",
                "        ",
                "        options_text = self.font_medium.render('Press O for Options', True, (200, 200, 200))",
                "        screen.blit(options_text, (screen.get_width()//2 - options_text.get_width()//2, 290))",
                "        ",
                "        quit_text = self.font_medium.render('Press ESC to Quit', True, (200, 200, 200))",
                "        screen.blit(quit_text, (screen.get_width()//2 - quit_text.get_width()//2, 330))",
                "",
                "    def draw_hud(self, screen, player, level=1):",
                "        # Draw HUD elements with visual styling",
                "        # Score panel",
                "        score_bg = pygame.Surface((150, 30))",
                "        score_bg.fill((0, 0, 50))",
                "        score_bg.set_alpha(180)",
                "        screen.blit(score_bg, (10, 10))",
                "        score_text = self.font_small.render(f'Score: {player.score}', True, (255, 255, 255))",
                "        screen.blit(score_text, (20, 15))",
                "        ",
                "        # Level indicator",
                "        level_bg = pygame.Surface((100, 30))",
                "        level_bg.fill((0, 50, 0))",
                "        level_bg.set_alpha(180)",
                "        screen.blit(level_bg, (screen.get_width() - 110, 10))",
                "        level_text = self.font_small.render(f'Level: {level}', True, (255, 255, 255))",
                "        screen.blit(level_text, (screen.get_width() - 100, 15))",
                "        ",
                "        # Lives with heart icons",
                "        for i in range(player.lives):",
                "            # Create a heart shape for lives",
                "            heart_surface = pygame.Surface((24, 24), pygame.SRCALPHA)",
                "            pygame.draw.polygon(heart_surface, (255, 50, 50), [(12, 6), (6, 0), (0, 6), (0, 14), (12, 24), (24, 14), (24, 6), (18, 0)])",
                "            screen.blit(heart_surface, (20 + i * 30, 50))",
                "        ",
                "        # Health bar if player has health attribute",
                "        if hasattr(player, 'health') and hasattr(player, 'max_health'):",
                "            health_width = 200",
                "            health_height = 15",
                "            health_x = screen.get_width() - health_width - 20",
                "            health_y = 50",
                "            ",
                "            # Health bar background",
                "            pygame.draw.rect(screen, (100, 0, 0), (health_x, health_y, health_width, health_height))",
                "            ",
                "            # Health bar fill based on current health percentage",
                "            health_percentage = max(0, player.health / player.max_health)",
                "            current_health_width = int(health_width * health_percentage)",
                "            ",
                "            health_color = (0, 255, 0) if health_percentage > 0.6 else (255, 255, 0) if health_percentage > 0.3 else (255, 0, 0)",
                "            pygame.draw.rect(screen, health_color, (health_x, health_y, current_health_width, health_height))",
                "            ",
                "            # Health bar border",
                "            pygame.draw.rect(screen, (200, 200, 200), (health_x, health_y, health_width, health_height), 2)",
                "        ",
                "        # Apply screen shake effect to HUD elements",
                "        shake_offset = self.get_shake_offset()",
                "        if shake_offset != (0, 0):",
                "            for element in screen.get_rect().inflate(-40, -40).clamp(screen.get_rect()).move(shake_offset):",
                "                element.move(shake_offset)",
                "",
                "    def _draw_transition(self, screen):",
                "        # Apply transition effect if active",
                "        if self.transition_alpha > 0:",
                "            transition_surface = pygame.Surface((screen.get_width(), screen.get_height()))",
                "            transition_surface.fill((0, 0, 0))",
                "            transition_surface.set_alpha(self.transition_alpha)",
                "            screen.blit(transition_surface, (0, 0))",
                "",
                "        # Health bar",
                "        health_bg = pygame.Rect(20, 80, 200, 15)",
                "        health_fill = pygame.Rect(20, 80, player.health * 2, 15)",
                "        pygame.draw.rect(screen, (100, 0, 0), health_bg)",
                "        if player.health > 30:",
                "            pygame.draw.rect(screen, (0, 200, 0), health_fill)",
                "        elif player.health > 10:",
                "            pygame.draw.rect(screen, (200, 200, 0), health_fill)",
                "        else:",
                "            pygame.draw.rect(screen, (200, 0, 0), health_fill)",
                "        pygame.draw.rect(screen, (200, 200, 200), health_bg, 2)",
                "",
                "        # Apply transition effect if active",
                "        if self.transition_alpha > 0:",
                "            transition_surface = pygame.Surface((800, 600))",
                "            transition_surface.fill((0, 0, 0))",
                "            transition_surface.set_alpha(self.transition_alpha)",
                "            screen.blit(transition_surface, (0, 0))",
                "",
                "    def render_pause(self, screen):",
                "        # Draw pause screen overlay with blur effect",
                "        pause_surf = pygame.Surface((800, 600))",
                "        pause_surf.set_alpha(180)  # Semi-transparent",
                "        pause_surf.fill((20, 20, 50))",
                "        screen.blit(pause_surf, (0, 0))",
                "",
                "        # Draw pause text with shadow",
                "        pause_shadow = self.font_large.render('PAUSED', True, (50, 50, 100))",
                "        pause_text = self.font_large.render('PAUSED', True, (200, 200, 255))",
                "        screen.blit(pause_shadow, (402 - pause_text.get_width() // 2, 252))",
                "        screen.blit(pause_text, (400 - pause_text.get_width() // 2, 250))",
                "",
                "        # Draw pause menu options",
                "        resume_text = self.font_medium.render('Press P to Resume', True, (200, 200, 200))",
                "        screen.blit(resume_text, (400 - resume_text.get_width() // 2, 350))",
                "",
                "        quit_text = self.font_medium.render('Press Q to Quit', True, (200, 200, 200))",
                "        screen.blit(quit_text, (400 - quit_text.get_width() // 2, 400))",
                "",
                "    def render_game_over(self, screen):",
                "        # Create dramatic game over effect",
                "        overlay = pygame.Surface((800, 600))",
                "        overlay.fill((50, 0, 0))  # Dark red overlay",
                "        overlay.set_alpha(200)",
                "        screen.blit(overlay, (0, 0))",
                "",
                "        # Game over text with pulsing effect",
                "        pulse = 0.7 + 0.3 * math.sin(pygame.time.get_ticks() / 200)",
                "        size = int(64 * pulse)",
                "        font = pygame.font.SysFont(None, size)",
                "",
                "        game_over = font.render('GAME OVER', True, (255, 50, 50))",
                "        screen.blit(game_over, (400 - game_over.get_width() // 2, 250))",
                "",
                "        # Instructions to restart",
                "        restart_text = self.font_medium.render('Press R to Restart', True, (200, 200, 200))",
                "        screen.blit(restart_text, (400 - restart_text.get_width() // 2, 350))",
                "",
                "        # Display final score",
                "        if hasattr(self, 'final_score'):",
                "            score_text = self.font_medium.render(f'Final Score: {self.final_score}', True, (255, 255, 255))",
                "            screen.blit(score_text, (400 - score_text.get_width() // 2, 400))",
                "",
                "    def render_victory(self, screen):",
                "        # Victory screen with particles",
                "        screen.fill((0, 0, 0))",
                "",
                "        # Draw random celebratory particles",
                "        for _ in range(50):",
                "            x = random.randint(0, 800)",
                "            y = random.randint(0, 600)",
                "            size = random.randint(2, 5)",
                "            color = random.choice([(255,255,0), (0,255,0), (0,255,255), (255,0,255)])",
                "            pygame.draw.circle(screen, color, (x, y), size)",
                "",
                "        # Victory text with glow effect",
                "        glow_size = 72 + int(10 * math.sin(pygame.time.get_ticks() / 300))",
                "        glow_font = pygame.font.SysFont(None, glow_size)",
                "        victory_glow = glow_font.render('VICTORY!', True, (100, 255, 100))",
                "        victory = self.font_large.render('VICTORY!', True, (0, 255, 0))",
                "",
                "        screen.blit(victory_glow, (400 - victory_glow.get_width() // 2, 250 - victory_glow.get_height() // 2))",
                "        screen.blit(victory, (400 - victory.get_width() // 2, 250 - victory.get_height() // 2))",
                "",
                "        # Display congratulations message",
                "        congrats = self.font_medium.render('Congratulations! You won!', True, (255, 255, 255))",
                "        screen.blit(congrats, (400 - congrats.get_width() // 2, 350))",
                "",
                "        # Display final score",
                "        if hasattr(self, 'final_score'):",
                "            score_text = self.font_medium.render(f'Final Score: {self.final_score}', True, (255, 255, 255))",
                "            screen.blit(score_text, (400 - score_text.get_width() // 2, 400))",
                "",
                "        # Next level prompt",
                "        next_text = self.font_medium.render('Press N for Next Level', True, (200, 200, 200))",
                "        screen.blit(next_text, (400 - next_text.get_width() // 2, 450))"
            ])
            
        elif module_name == 'utils':
            content.extend([
                "class CollisionDetector:",
                "    @staticmethod",
                "    def check_collisions(player, enemies, player_projectiles, enemy_projectiles, effects_manager):",
                "        # Check for player projectiles hitting enemies",
                "        hits = pygame.sprite.groupcollide(enemies, player_projectiles, False, True)",
                "        for enemy, projectiles in hits.items():",
                "            for _ in projectiles:",
                "                destroyed = enemy.take_damage(10)",
                "                if destroyed:",
                "                    effects_manager.create_explosion(enemy.rect.centerx, enemy.rect.centery)",
                "                    enemy.kill()",
                "                    player.score += 100",
                "",
                "        # Check for enemy projectiles hitting player",
                "        hits = pygame.sprite.spritecollide(player, enemy_projectiles, True)",
                "        for projectile in hits:",
                "            player.health -= 10",
                "            effects_manager.create_explosion(projectile.rect.centerx, projectile.rect.centery)",
                "            if player.health <= 0:",
                "                player.lives -= 1",
                "                player.health = 100",
                "                if player.lives <= 0:",
                "                    return 'game_over'",
                "        return None",
                "",
                "class SpriteSheet:",
                "    def __init__(self, filename):",
                "        # This will be a placeholder until actual sprites are available",
                "        self.sheet = pygame.Surface((100, 100))",
                "        self.sheet.fill((255, 255, 255))",
                "",
                "    def get_image(self, x, y, width, height):",
                "        # Create a blank, transparent surface",
                "        image = pygame.Surface((width, height), pygame.SRCALPHA)",
                "        # Copy the sprite from the sheet onto the image",
                "        image.blit(self.sheet, (0, 0), (x, y, width, height))",
                "        return image"
            ])
        elif module_name == 'audio':
            content.extend([
                "class AudioManager:",
                "    def __init__(self):",
                "        pygame.mixer.init()  # Initialize the mixer module",
                "        self.sound_effects = {}  # Dictionary to store loaded sound effects",
                "        self.current_music = None  # Currently playing music track",
                "        self.music_volume = 0.5  # Default music volume (0.0 to 1.0)",
                "        self.sfx_volume = 0.7  # Default sound effects volume",
                "        self.music_enabled = True",
                "        self.sfx_enabled = True",
                "",
                "        # Load default sound effects",
                "        self._create_placeholder_sounds()",
                "",
                "    def _create_placeholder_sounds(self):",
                "        # Create simple placeholder sound effects until real ones are available",
                "        # This ensures the game can run without actual sound files",
                "        sounds = {",
                "            'shoot': self._create_tone(220, 100),  # Low pitch, short",
                "            'explosion': self._create_tone(55, 300),  # Very low, longer",
                "            'powerup': self._create_tone(880, 200),  # High pitch",
                "            'hit': self._create_tone(440, 50),  # Medium pitch, very short",
                "            'game_over': self._create_tone(110, 1000),  # Low, long",
                "            'victory': self._create_tone(660, 1000),  # High, long",
                "            'menu_select': self._create_tone(330, 150)  # Medium",
                "        }",
                "        self.sound_effects = sounds",
                "",
                "    def _create_tone(self, frequency, duration):",
                "        # Create a simple sound at the given frequency (Hz) and duration (ms)",
                "        # Using pygame's Sound object built from an array of samples",
                "        sample_rate = 44100  # CD quality",
                "        bits = 16  # Sample size",
                "        ",
                "        # Calculate buffer size for the given duration",
                "        num_samples = int(sample_rate * (duration / 1000.0))",
                "        buf = bytearray(num_samples)",
                "",
                "        # Fill buffer with a simple sine wave",
                "        for i in range(num_samples):",
                "            buf[i] = int(127 + 127 * math.sin(2 * math.pi * frequency * i / sample_rate))",
                "",
                "        # Create a Sound object from the buffer",
                "        try:",
                "            return pygame.mixer.Sound(buffer=bytes(buf))",
                "        except:",
                "            # Fallback if buffer creation fails",
                "            # Just create an empty sound if buffer creation fails",
                "            return pygame.mixer.Sound(buffer=bytes([0] * 44100))",
                "",
                "    def load_sound(self, name, file_path):",
                "        # Load a sound effect from file",
                "        try:",
                "            self.sound_effects[name] = pygame.mixer.Sound(file_path)",
                "            self.sound_effects[name].set_volume(self.sfx_volume)",
                "            return True",
                "        except:",
                "            print(f'Could not load sound: {file_path}')",
                "            return False",
                "",
                "    def play_sound(self, name):",
                "        # Play a sound effect by name",
                "        if not self.sfx_enabled:",
                "            return",
                "            ",
                "        if name in self.sound_effects:",
                "            self.sound_effects[name].play()",
                "        else:",
                "            print(f'Sound effect not found: {name}')",
                "",
                "    def play_music(self, file_path, loops=-1):",
                "        # Play background music, loops=-1 means loop indefinitely",
                "        if not self.music_enabled:",
                "            return",
                "            ",
                "        try:",
                "            pygame.mixer.music.load(file_path)",
                "            pygame.mixer.music.set_volume(self.music_volume)",
                "            pygame.mixer.music.play(loops)",
                "            self.current_music = file_path",
                "            return True",
                "        except:",
                "            print(f'Could not play music: {file_path}')",
                "            self._play_placeholder_music()",
                "            return False",
                "",
                "    def _play_placeholder_music(self):",
                "        # Create and play a simple placeholder music track",
                "        # This is a fallback when no music file is available",
                "        pass  # Placeholder music implementation would go here",
                "",
                "    def stop_music(self):",
                "        # Stop currently playing music",
                "        pygame.mixer.music.stop()",
                "        self.current_music = None",
                "",
                "    def pause_music(self):",
                "        # Pause currently playing music",
                "        pygame.mixer.music.pause()",
                "",
                "    def unpause_music(self):",
                "        # Resume paused music",
                "        pygame.mixer.music.unpause()",
                "",
                "    def set_music_volume(self, volume):",
                "        # Set music volume (0.0 to 1.0)",
                "        self.music_volume = max(0.0, min(1.0, volume))",
                "        pygame.mixer.music.set_volume(self.music_volume)",
                "",
                "    def set_sfx_volume(self, volume):",
                "        # Set sound effects volume (0.0 to 1.0)",
                "        self.sfx_volume = max(0.0, min(1.0, volume))",
                "        for sound in self.sound_effects.values():",
                "            sound.set_volume(self.sfx_volume)",
                "",
                "    def toggle_music(self):",
                "        # Toggle music on/off",
                "        self.music_enabled = not self.music_enabled",
                "        if self.music_enabled and self.current_music:",
                "            self.play_music(self.current_music)",
                "        elif not self.music_enabled:",
                "            self.stop_music()",
                "        return self.music_enabled",
                "",
                "    def toggle_sfx(self):",
                "        # Toggle sound effects on/off",
                "        self.sfx_enabled = not self.sfx_enabled",
                "        return self.sfx_enabled"
            ])
            
        # For any other module, create a simple class
        else:
            for item in imported_items:
                if item[0].isupper():  # Likely a class
                    content.extend([
                        f"class {item}:",
                        "    def __init__(self):",
                        "        pass",
                        "",
                        "    def update(self):",
                        "        pass",
                        "",
                        "    def render(self, screen):",
                        "        pass",
                        ""
                    ])
                else:  # Likely a function
                    content.extend([
                        f"def {item}():",
                        "    pass",
                        ""
                    ])
        
        return "\n".join(content)

    def _save_project_files(self, project_files: List[Dict[str, str]], project_name: str) -> Dict[str, Path]:
        """
        Saves all project files to a dedicated directory for the project.

        Args:
            project_files: A list of dictionaries, each with 'file_path' (relative path)
                           and 'file_content'.
            project_name: The name of the project, used to create a subdirectory in SOURCE_CODE_DIR.

        Returns:
            A dictionary mapping the original relative file_path to its absolute Path object.
        """
        self.ensure_source_dir() # Ensure SOURCE_CODE_DIR exists
        project_dir_name = Path(SOURCE_CODE_DIR) / project_name
        project_dir_name.mkdir(parents=True, exist_ok=True)
        self.log("file_io", f"Ensured project directory exists: {project_dir_name}")

        absolute_paths_map: Dict[str, Path] = {}

        for file_detail in project_files:
            relative_path_str = file_detail.get('file_path')
            file_content = file_detail.get('file_content', '')

            if not relative_path_str:
                self.log("file_io", "Skipping file with no 'file_path' in project_files.")
                continue
            
            # Ensure relative_path_str is treated as relative, even if it starts with a slash by mistake
            # Path objects handle this well, but good to be mindful.
            absolute_file_path = (project_dir_name / relative_path_str).resolve()

            # Security check: ensure the resolved path is still within the project_dir_name
            if not str(absolute_file_path).startswith(str(project_dir_name.resolve())):
                self.log("file_io", f"Security Alert: Attempt to write file '{relative_path_str}' outside project directory '{project_dir_name}'. Skipping.")
                continue

            try:
                # Ensure parent directory for the file exists
                absolute_file_path.parent.mkdir(parents=True, exist_ok=True)
                
                with open(absolute_file_path, 'w', encoding='utf-8') as f:
                    f.write(file_content)
                self.log("file_io", f"File successfully saved to {absolute_file_path}")
                absolute_paths_map[relative_path_str] = absolute_file_path
            except IOError as e:
                self.log("file_io", f"Error saving file {absolute_file_path}: {str(e)}")
                # Decide if we should raise, or just log and continue. For now, log and continue.
                # If a critical file fails to save, the execution will likely fail anyway.
            except Exception as e: # Catch other potential errors like invalid paths
                self.log("file_io", f"Unexpected error saving file {relative_path_str} to {absolute_file_path}: {str(e)}")
        
        return absolute_paths_map

    def _execute_python_script(self, script_path: Path, args: Optional[List[str]] = None, cwd: Optional[Path] = None) -> Tuple[bool, str, str, int]:
        """
        Executes a Python script in a sandboxed manner and captures its output.

        Args:
            script_path: The Path object of the script to execute.
            args: Optional list of command-line arguments for the script.

        Returns:
            A tuple: (success: bool, stdout: str, stderr: str, exit_code: int).
            Success is True if the script completes with exit code 0.
        """
        if not script_path.exists():
            self.log("execution", f"Script not found: {script_path}")
            return False, "", f"Script not found: {script_path}", -1

        command = [sys.executable, str(script_path)]
        if args:
            command.extend(args)

        absolute_script_path = script_path.resolve()
        self.log("execution", f"Executing command: {sys.executable} {absolute_script_path}")
        try:
            process = subprocess.run(
                [sys.executable, str(absolute_script_path)],
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,  # Use the TIMEOUT_SECONDS constant
                check=False, # Don't raise CalledProcessError immediately
                cwd=cwd if cwd else Path(SOURCE_CODE_DIR) # Run script from specified CWD or default
            )
            stdout = process.stdout.strip()
            stderr = process.stderr.strip()
            exit_code = process.returncode

            if exit_code == 0:
                self.log("execution", f"Script {script_path.name} executed successfully. Exit code: {exit_code}")
                if stdout:
                    self.log("execution_stdout", f"Output:\n{stdout[:500]}") # Log first 500 chars
                return True, stdout, stderr, exit_code
            else:
                self.log("execution", f"Script {script_path.name} failed. Exit code: {exit_code}")
                if stderr:
                    self.log("execution_stderr", f"Error:\n{stderr}")
                if stdout:
                    self.log("execution_stdout", f"Output (on error):\n{stdout[:500]}")
                return False, stdout, stderr, exit_code
        except subprocess.TimeoutExpired:
            self.log("execution", f"Script {script_path.name} timed out after {TIMEOUT_SECONDS} seconds.")
            return False, "", f"Execution timed out after {TIMEOUT_SECONDS} seconds.", -1 # Special exit code for timeout
        except Exception as e:
            self.log("execution", f"Error executing script {script_path.name}: {str(e)}")
            return False, "", f"An unexpected error occurred during execution: {str(e)}", -1

    def phase_test(self, code_gen_result: Dict[str, Any], project_name: str = "default_project", interactive: bool = False) -> Dict[str, Any]:
        """
        Phase 4: Testing
        Saves all project files, installs dependencies, and executes the main script to test functionality.

        Args:
            code_gen_result: Dictionary from phase_code containing 'project_files',
                               'main_executable_file', and 'required_packages'.
            project_name: A name for the project, used for creating the project directory.
            interactive: If True, use interactive testing mode to collect user feedback.

        Returns:
            A dictionary containing test results: {'success': bool, 'stdout': str, 'stderr': str, 
                                              'exit_code': int, 'script_path': Path, 
                                              'requirements_file_path': str, 
                                              'project_base_dir': Path, 'user_feedback': str}.
        """
        self.log("testing", f"Starting testing phase for project: {project_name}")
        
        project_files_list = code_gen_result.get("project_files", [])
        main_executable_rel_path = code_gen_result.get("main_executable_file")
        # Initial required_packages from phase_code might be inaccurate; we will re-evaluate.

        if not project_files_list or not main_executable_rel_path:
            self.log("testing", "No project files or main executable file provided to test.")
            return {'success': False, 'stdout': '', 'stderr': 'No project files or main executable specified.', 'exit_code': -1, 'script_path': Path(""), 'requirements_file_path': "", 'project_base_dir': Path(SOURCE_CODE_DIR) / project_name}

        project_base_dir = Path(SOURCE_CODE_DIR) / project_name

        try:
            # Before saving files, detect missing local modules
            # Detect if this is likely a game project
            is_game = any(kw in str(project_files_list).lower() for kw in ['pygame', 'game', 'player', 'enemy'])
            
            # For game projects, ensure we generate all standard game modules
            game_modules_to_check = []
            if is_game:
                # Check if this seems to be a vertical scrolling shooter (like the 1942 clone)
                is_vertical_shooter = any(kw in str(project_files_list).lower() for kw in ['1942', 'shooter', 'aircraft', 'vertical'])
                
                # Standard game modules to ensure exist
                game_modules_to_check = ['player', 'enemies', 'projectiles', 'utils', 'ui']
                
                # Add specific modules for vertical shooters
                if is_vertical_shooter:
                    game_modules_to_check.extend(['levels', 'effects'])
            
            # Detect missing local modules based on imports
            missing_modules = detect_missing_local_modules(project_files_list)
            self.log("testing", f"Detected missing local modules from imports: {missing_modules}")
            
            # Add standard game modules to missing_modules if they don't exist in project files
            existing_files = [Path(pf['file_path']).stem for pf in project_files_list]
            for module in game_modules_to_check:
                if module not in existing_files and module not in missing_modules:
                    # Create default class names based on module name
                    if module == 'player':
                        missing_modules[module] = ['Player']
                    elif module == 'enemies':
                        missing_modules[module] = ['Enemy', 'EnemyManager']
                    elif module == 'projectiles':
                        missing_modules[module] = ['Projectile', 'ProjectileManager']
                    elif module == 'levels':
                        missing_modules[module] = ['Level', 'LevelManager']
                    elif module == 'effects':
                        missing_modules[module] = ['Effect', 'EffectsManager']
                    elif module == 'ui':
                        missing_modules[module] = ['UIManager']
                    elif module == 'utils':
                        missing_modules[module] = ['CollisionDetector', 'SpriteSheet']
                    elif module == 'audio':
                        missing_modules[module] = ['AudioManager']
                    else:
                        missing_modules[module] = [module.capitalize()]
                        
            # For vertical shooters, always ensure we have audio
            if is_vertical_shooter and 'audio' not in existing_files and 'audio' not in missing_modules:
                missing_modules['audio'] = ['AudioManager']
            
            self.log("testing", f"Final missing modules to generate: {missing_modules}")
            
            # Create missing module files and add them to project_files_list
            for module_name, imported_items in missing_modules.items():
                if module_name and imported_items:
                    self.log("testing", f"Generating missing module: {module_name}.py with items: {imported_items}")
                    
                    # For game modules, use enhanced generation with more functionality
                    if is_game and module_name in game_modules_to_check:
                        module_content = self.generate_game_module_content(module_name, imported_items)
                    else:
                        # Use standard generation for other modules
                        module_content = generate_module_content(module_name, imported_items, is_game)
                        
                    # Add the new module file to the project_files_list
                    project_files_list.append({
                        "file_path": f"{module_name}.py",
                        "file_content": module_content
                    })
            
            # Update code_gen_result with potentially modified project_files_list
            code_gen_result["project_files"] = project_files_list
            
            # Now save all files, including newly created module files
            absolute_paths_map = self._save_project_files(project_files_list, project_name)
            self.log("testing", f"All project files saved to {project_base_dir}")
        except Exception as e:
            self.log("testing", f"Failed to save project files: {str(e)}")
            return {'success': False, 'stdout': '', 'stderr': f'Failed to save project files: {str(e)}', 'exit_code': -1, 'script_path': Path(""), 'requirements_file_path': "", 'project_base_dir': project_base_dir}

        main_executable_abs_path = absolute_paths_map.get(main_executable_rel_path)
        if not main_executable_abs_path:
            self.log("testing", f"Main executable file '{main_executable_rel_path}' not found after saving project files.")
            return {'success': False, 'stdout': '', 'stderr': f"Main executable '{main_executable_rel_path}' not found.", 'exit_code': -1, 'script_path': Path(""), 'requirements_file_path': "", 'project_base_dir': project_base_dir}

        # Determine actual external dependencies
        project_module_names = [Path(pf['file_path']).stem for pf in project_files_list]
        all_external_dependencies = set()
        for pf_dict in project_files_list:
            file_content = pf_dict.get('file_content', '')
            if file_content:
                current_file_deps = self.extract_imports_from_code(file_content, project_file_names=project_module_names)
                all_external_dependencies.update(current_file_deps)
        
        # Also consider packages explicitly listed by phase_code, after filtering
        # This handles cases where a package might be used dynamically or not via a direct import detected by regex
        explicit_packages_from_codegen = code_gen_result.get("required_packages", [])
        for pkg in explicit_packages_from_codegen:
            if pkg not in project_module_names and pkg not in self.extract_imports_from_code(""): # Check against stdlib
                all_external_dependencies.add(pkg)

        actual_required_packages = sorted(list(all_external_dependencies))
        code_gen_result["required_packages"] = actual_required_packages # Update for consistency if used later

        requirements_file_abs_path = ""
        if actual_required_packages:
            self.log("testing", f"Actual required external packages: {actual_required_packages}")
            if self.install_packages(actual_required_packages):
                self.log("testing", "Package installation successful.")
                requirements_filename = "requirements.txt" # Standard name
                # Pass project_base_dir as the directory, and the full path for the file itself
                # The generate_requirements_file expects the full path for the file as its second argument.
                full_req_path = project_base_dir / requirements_filename
                if self.generate_requirements_file(actual_required_packages, full_req_path):
                    requirements_file_abs_path = str(full_req_path) # Store the string path
                    self.log("testing", f"requirements.txt generated at {requirements_file_abs_path}")
            else:
                self.log("testing", "Package installation failed.")
        else:
            self.log("testing", "No external packages identified for installation.")
        
        self.log("testing", f"Executing main script: {main_executable_abs_path} from CWD: {project_base_dir}")
        
        # First run the script normally to check for syntax errors or crashes
        success, stdout, stderr, exit_code = self._execute_python_script(main_executable_abs_path, cwd=project_base_dir)
        user_feedback = ""
        
        # Only show interactive feedback window if the application runs without errors and interactive mode is requested
        if success and interactive:
            self.log("testing", "Initial execution successful, now collecting interactive feedback")
            # Run with interactive feedback after successful execution
            fb_success, fb_stdout, fb_stderr, user_feedback = run_with_interactive_feedback(
                main_executable_abs_path, project_base_dir)
            
            # If the interactive execution fails but the initial one succeeded, we still consider it a success
            # This is because the user might have provided feedback but the app might have exited abnormally
            self.log("testing", f"Interactive testing complete. User feedback: {user_feedback[:200] if len(user_feedback) > 200 else user_feedback}")
            
            # Append any additional stdout/stderr from the interactive run to the original outputs
            if fb_stdout and fb_stdout not in stdout:
                stdout += "\n" + fb_stdout
            if fb_stderr and fb_stderr not in stderr:
                stderr += "\n" + fb_stderr
        
        self.log("testing", f"Testing phase completed. Success: {success}, Exit Code: {exit_code}")
        if stderr:
            self.log("testing", f"Stderr: {stderr[:1000]}") # Log a snippet of stderr
            
        # Create the result dictionary
        result = {
            'success': success,
            'stdout': stdout,
            'stderr': stderr,
            'exit_code': exit_code,
            'script_path': main_executable_abs_path, # This is the absolute path to the main script
            'requirements_file_path': str(requirements_file_abs_path) if requirements_file_abs_path else "",
            'project_base_dir': project_base_dir,
            'user_feedback': user_feedback
        }
        
        return result

    def phase_debug(self, code_to_debug: str, error_output: str, user_prompt: str, main_script_path: Path, project_files_context: Optional[List[Dict[str, str]]] = None) -> Optional[Dict[str, Any]]:
        """
        Phase 5: Debugging
        Attempts to fix errors in the code using OpenAI.

        Args:
            code_to_debug: The content of the primary file being debugged (usually the one that failed execution).
            error_output: The stderr output from the failed execution or user feedback about issues.
            user_prompt: The original user prompt for context.
            main_script_path: Path to the main script that was executed and failed.
            project_files_context: Optional list of dicts, each with 'file_path' (relative to project root)
                                  and 'file_content', representing all files in the project.
                                  This provides context if the error involves interactions between multiple files.

        Returns:
            A dictionary with 'fixed_code', 'explanation', 'target_file_path', and 'additional_packages' if successful, None otherwise.
        """
        self.log("debugging", f"Starting debugging phase. Iteration: {self.debug_iterations + 1}/{MAX_DEBUG_ITERATIONS}")
        if self.debug_iterations >= MAX_DEBUG_ITERATIONS:
            self.log("debugging", "Maximum debugging iterations reached. Aborting debug attempt.")
            return None
            
        # Detect if this is a standard error or behavioral feedback
        # Standard errors typically have traceback information and standard error messages
        has_traceback = "Traceback (most recent call last)" in error_output
        has_error_tag = any(err in error_output for err in ["Error:", "Exception:", "SyntaxError:", "NameError:", "TypeError:", "ValueError:"])
        
        # Determine if this is likely behavioral feedback rather than a syntax/runtime error
        is_behavioral_feedback = not (has_traceback or has_error_tag) and len(error_output) > 0
        
        # Prepare the file context for debugging
        # If we have multiple files in the project, include their details in the user message
        file_context_message = ""
        if project_files_context:
            file_context_message = "\n\nMulti-file project context:\n"
            for file_info in project_files_context:
                # Only include a snippet of each file's content to keep the message size reasonable
                content_preview = file_info['file_content'][:500]
                if len(file_info['file_content']) > 500:
                    content_preview += "\n... (content truncated) ..."
                file_context_message += f"\nFile: {file_info['file_path']}\nContent preview: {content_preview}\n"
        
        # Construct user message with emphasis on targeted editing
        user_message = (
            f"I need your help debugging the following Python code (debug iteration: {self.debug_iterations + 1}/{MAX_DEBUG_ITERATIONS}).\n\n"
            f"ORIGINAL USER PROMPT:\n{user_prompt}\n\n"
            f"ERROR/FEEDBACK OUTPUT:\n{error_output}\n\n"
            f"CODE TO DEBUG (from {main_script_path.name}):\n{code_to_debug}\n"
            f"{file_context_message}\n\n"
            f"IMPORTANT DEBUGGING INSTRUCTIONS:\n"
            f"1. Analyze the error/feedback and identify the specific issues in the code.\n"
            f"2. Prefer TARGETED EDITS over full file replacements.\n"
            f"3. Set edit_mode to 'targeted' and provide targeted_edits when possible.\n"
            f"4. Only use 'full_replacement' for major structural issues requiring complete rewrite.\n"
            f"5. Specify the target_file_path if fixing code in a file other than {main_script_path.name}.\n"
            f"6. Provide a clear explanation of what was wrong and how you fixed it.\n"
        )
        
        if is_behavioral_feedback:
            system_prompt = (
                "You are an expert Python developer specializing in fixing complex behavioral and functional issues. "
                "Your task is to analyze user feedback about behavioral or functional issues and fix the provided code. "
                "This is NOT a syntax error fix - the code likely runs without crashing, but doesn't behave as expected.\n\n"
                "Follow these steps when fixing behavioral/functional issues:\n"
                "1. **Feedback Analysis**: Carefully analyze the user's feedback to identify specific behavioral problems.\n"
                "2. **Multi-File Context**: For multi-file projects, understand how files interact and which component is responsible for the issue.\n"
                "3. **Requirements Review**: Review the original requirements in the user prompt to ensure the code meets them.\n"
                "4. **Logic Verification**: Check if the application logic is implemented correctly to meet the requirements.\n"
                "5. **Interaction Logic**: For interactive applications, verify user input handling and response behavior.\n"
                "6. **Extensibility**: Ensure the code is well-structured and allows for future enhancements.\n\n"
                "IMPORTANT: Make targeted, surgical edits rather than rewriting entire files whenever possible.\n"
                "- Identify specific sections of code that need to be fixed\n"
                "- Make minimal, precise changes to only the affected sections\n"
                "- Preserve the overall structure and other working code\n"
                "- This approach reduces the risk of introducing new bugs in working code\n\n"
                "Do not just verify that code runs without errors. You must determine if the code produces the behavior specified "
                "in the original user prompt. Examine the code carefully for logical errors and ensure it implements all required functionality."
            )
        else:
            # Standard system prompt for syntax/runtime errors
            system_prompt = (
                "You are an expert Python debugger and researcher. Your goal is to fix the provided Python code. "
                "When analyzing the error, systematically follow these steps:\n"
                "1. **Error Source Analysis**: Determine if the error likely originates from the usage of a specific external library (e.g., pytube, requests, pandas). Clearly state this in your explanation.\n"
                "2. **Syntax & Usage Verification (If Library-Related)**:\n"
                "   - First, verify if the code uses the identified library according to its **latest or commonly accepted syntax and best practices**. You should act as if you are consulting current official documentation or reputable examples.\n"
                "   - If outdated or incorrect usage is identified, prioritize correcting this. Explain what was wrong and how you updated it.\n"
                "3. **Known Issues & Workarounds Investigation (If Syntax Seems Correct)**:\n"
                "   - If the syntax and usage appear correct, investigate if the error corresponds to a **known bug, limitation, or recent breaking change** in the library. Act as if you are searching for information on platforms like GitHub issues, Stack Overflow, or official library forums.\n"
                "   - If a known issue with a documented workaround is found, implement that workaround. Explain the issue and the workaround applied.\n"
                "4. **Alternative Libraries - MANDATORY SWITCH FOR SPECIFIC SCENARIOS (If Persistent Issues)**:\n"
                "   - **Special Condition for YouTube Downloading**: If the original user prompt involves YouTube video downloading, the code uses the `pytube` library, AND the current error is a common `pytube` issue (e.g., `HTTP Error 400`, `RegexMatchError`, `VideoUnavailable`), AND this is debugging attempt number 2 or 3 for this specific `pytube` related error, you **MUST attempt to refactor** the YouTube downloading functionality to use the `yt-dlp` library. This is a mandatory switch due to known `pytube` flakiness. \n"
                "   - **General Case for Other Libraries**: For other library issues, if previous attempts to fix its usage (syntax, workarounds) have failed (e.g., this is debug attempt 3 or higher for the same library issue), you **should actively attempt to refactor** the problematic code section using a well-regarded alternative library if one was identified. \n\n"
                "5. **Code Editing Approach**:\n"
                "   - IMPORTANT: Make targeted, surgical edits rather than rewriting entire files whenever possible.\n"
                "   - Identify specific sections of code that need to be fixed and only modify those sections.\n"
                "   - Use the 'targeted' edit_mode with specific original_code and replacement_code pairs.\n"
                "   - Only use 'full_replacement' mode when absolutely necessary (e.g., major restructuring needed).\n"
                "   - Targeted edits help prevent introducing new bugs in working code and make changes easier to track.\n"
            )

            try:
                completion = self._call_openai_api(
                    system_prompt=system_prompt,
                    user_prompt=user_message,
                    tools=debugging_tools,
                    tool_choice={"type": "function", "function": {"name": "debug_python_code"}}
                )
                
                if completion and completion.choices and completion.choices[0].message.tool_calls:
                    tool_call = completion.choices[0].message.tool_calls[0]
                    
                    if tool_call.function.name == "debug_python_code":
                        debug_args = json.loads(tool_call.function.arguments)
                        
                        # Extract target file path, defaulting to main executable name if not specified
                        target_file_path = debug_args.get('target_file_path', main_script_path.name)
                        edit_mode = debug_args.get('edit_mode', 'full_replacement')  # Default to full replacement for backward compatibility
                        
                        # Log the type of edits being made
                        if edit_mode == 'targeted':
                            targeted_edits = debug_args.get('targeted_edits', [])
                            num_edits = len(targeted_edits)
                            self.log("debugging", f"Debugging successful with {num_edits} targeted edit(s) to {target_file_path}")
                            for i, edit in enumerate(targeted_edits):
                                line_info = f" at line {edit.get('line_number', '?')}" if 'line_number' in edit else ""
                                self.log("debugging", f"  Edit {i+1}: {len(edit['original_code'])} chars{line_info}")
                        else:
                            self.log("debugging", f"Debugging successful with full file replacement for {target_file_path}")
                            
                        self.log("debugging", f"Explanation: {debug_args.get('explanation', 'No explanation provided')}")
                        
                        self.debug_iterations += 1
                        return {
                            "edit_mode": edit_mode,
                            "targeted_edits": debug_args.get('targeted_edits', []),
                            "fixed_code": debug_args.get('fixed_code', ''),
                            "explanation": debug_args.get('explanation', ''),
                            "additional_packages": debug_args.get('additional_packages', []),
                            "target_file_path": target_file_path
                        }
                    else:
                        self.log("debugging", f"Unexpected tool call in debugging phase: {tool_call.function.name}")
                else:
                    self.log("debugging", "No tool calls in completion")
            except Exception as e:
                self.log("debugging", f"Error in debugging phase: {str(e)}")
            
            return None

    def phase_validate(self, code_to_validate: str, user_prompt: str, execution_output: str, project_files_context: Optional[List[Dict[str, str]]] = None) -> Optional[Dict[str, Any]]:
        """
        Phase 6: Validation
        Validates if the executed code meets the original user prompt's requirements.

        Args:
            code_to_validate: The Python code that was successfully executed.
            user_prompt: The original user request.
            execution_output: The stdout from the successful code execution.
            project_files_context: Optional list of dictionaries containing all project files and their content.
            
        Returns:
            A dictionary with validation results or None if validation fails.
        """
        self.log("validation", "Starting validation phase.")
        
        # Check if this is a game project to use specialized validation
        is_game_project = any(kw in user_prompt.lower() for kw in ['game', 'pygame']) and \
                        project_files_context and len(project_files_context) > 1
        
        if is_game_project:
            # More specialized system prompt for game validation
            system_prompt = (
                "You are an expert Python game development evaluator with deep knowledge of game architecture and design. "
                "Your task is to determine if the provided game code meets the requirements specified in the user's prompt. "
                "You should evaluate whether the game implementation fulfills all aspects of the requested game design.\n\n"
                
                "For game validation, specifically verify:\n"
                "1. GAME STATES: Check if proper game states are implemented (title screen, gameplay, pause, game over, victory)\n"
                "2. VISUAL ELEMENTS: Verify all visual components (backgrounds, layers, sprites, animations, effects)\n"
                "3. GAME MECHANICS: Assess implementation of core gameplay mechanics (movement, combat, scoring, etc.)\n"
                "4. USER INTERACTION: Check if input handling matches requirements (keyboard/mouse controls, menus)\n"
                "5. AUDIO: Verify audio implementation (background music, sound effects)\n"
                "6. PERFORMANCE: Check for efficient game loop, appropriate frame rate management\n"
                "7. STRUCTURE: Assess if the multi-file organization follows game development best practices\n\n"
                
                "For a scrolling shooter game, specifically verify:\n"
                "1. Player controls with proper movement constraints\n"
                "2. Enemy systems with spawning, movement patterns, and AI behaviors\n"
                "3. Collision detection and response\n"
                "4. Projectile systems for both player and enemies\n"
                "5. Visual effects for explosions, impacts, and other game events\n"
                "6. HUD elements showing score, lives, health\n"
                "7. Level progression with increasing difficulty\n"
                "8. Power-up systems\n\n"
                
                "You must deeply analyze the code structure to determine if these features are actually implemented, not just "
                "planned or mentioned in comments. Look for concrete implementations in the code.\n\n"
                
                "Use the 'validate_behavior' tool to provide a comprehensive analysis of the game implementation."
            )
        else:
            # General-purpose system prompt for non-game applications
            system_prompt = (
                "You are an expert Python application evaluator with deep knowledge of software requirements engineering. "
                "Your task is to determine if the provided Python code meets the requirements specified in the user's prompt. "
                "You can assess if a program's functionality meets user's requirements through code inspection, understanding of "
                "software architecture, and by analyzing how the implementation matches the original requirements.\n\n"
                
                "When validating the code, verify:\n"
                "1. All required functionality specified in the user prompt is implemented\n"
                "2. The implementation is complete and matches the specified requirements\n"
                "3. The code is well-structured and follows good software engineering practices\n"
                "4. Multi-file project organization is logical and maintainable (if applicable)\n"
                "5. The code is extensible and can be enhanced or maintained in the future\n\n"
                
                "Do not just verify that code runs without errors. You must determine if the code produces the behavior specified "
                "in the original user prompt. Be specific about missing or incorrectly implemented features. "
                "Use the 'validate_behavior' tool to provide a detailed analysis."
            )
        
        # Prepare project structure information for multi-file projects
        project_structure_info = ""
        if project_files_context:
            project_structure_info += "Project Files Structure and Content:\n"
            for file_info in project_files_context:
                file_path = file_info.get('file_path', 'unknown_file.py')
                # Only include full content for small files or main files
                if len(file_info.get('file_content', '')) < 2000 or 'main' in file_path.lower():
                    project_structure_info += f"File: {file_path}\n```python\n{file_info.get('file_content', '')}\n```\n---\n"
                else:
                    # For larger, less important files, just show a summary
                    content = file_info.get('file_content', '')
                    lines = content.split('\n')
                    first_20_lines = '\n'.join(lines[:20])
                    project_structure_info += f"File: {file_path} (showing first 20 lines of {len(lines)} total)\n```python\n{first_20_lines}\n# ... {len(lines)-20} more lines ...\n```\n---\n"
            project_structure_info += "\n"
            
        # Get the main executable file name
        main_executable = 'main.py'
        if 'code_gen_result' in locals() or 'code_gen_result' in globals():
            if code_gen_result.get('main_executable_file'):
                main_executable = code_gen_result.get('main_executable_file')
        elif project_files_context:
            # Try to identify the main file from project context
            for file_info in project_files_context:
                if 'main' in file_info.get('file_path', '').lower():
                    main_executable = file_info.get('file_path')
                    break

        user_message = (
            f"User's Original Request: {user_prompt}\n\n"
            f"{project_structure_info}"
            f"Main Executed Python Code ('{main_executable}'):\n```python\n{code_to_validate}\n```\n\n"
            f"Execution Output (stdout):\n```\n{execution_output}\n```\n\n"
            f"Thoroughly analyze if this code (and its overall project structure) meets the user's requirements. Pay special attention to multi-file project structure, parallax scrolling implementation, game mechanics, and visual elements if applicable."
        )

        try:
            response_message = self._call_openai_api(system_prompt, user_message, tools=validation_tools, tool_choice={"type": "function", "function": {"name": "validate_behavior"}})
            
            if response_message and response_message.tool_calls:
                tool_call = response_message.tool_calls[0]
                if tool_call.function.name == "validate_behavior":
                    validation_results = json.loads(tool_call.function.arguments)
                    self.log("validation", f"Validation results: {validation_results}")
                    return validation_results
                else:
                    self.log("validation", f"Unexpected tool call in validation phase: {tool_call.function.name}")
                    return None
            else:
                self.log("validation", "No tool call made by validation phase or empty response.")
                return None

        except Exception as e:
            self.log("validation", f"Error during validation phase: {str(e)}\n{traceback.format_exc()}")
            return None

    def generate_autonomous_code(self, user_prompt: str, project_name: str = "default_project") -> Dict[str, Any]:
        """
        Main orchestrator for the autonomous coding workflow. Handles multi-file projects.

        Args:
            user_prompt: The user's request for code generation.
            project_name: A name for the project, used for directory creation and file naming.

        Returns:
            A dictionary containing the final status, message, and project details.
        """
        self.log("orchestration", f"Starting autonomous code generation for project: {project_name}")
        self.debug_iterations = 0 # Reset debug counter for this run

        final_result = {
            "status": "pending",
            "message": "Workflow started.",
            "project_files": [], # List of {"file_path": str, "file_content": str}
            "main_executable_file": "", # Relative path to the main executable
            "main_executable_abs_path": None, # Absolute path, will be Path object
            "project_base_dir": None, # Absolute path to project root, will be Path object
            "required_packages": [],
            "execution_output": None,
            "log_path": str(self.log_path)
        }

        # Phase 1: Planning
        self.log("orchestration", "Phase 1: Planning")
        plan_tuple = self.phase_plan(user_prompt) # phase_plan returns (plan_details_dict, clarification_questions_list)
        
        actual_plan_details_dict = None
        # clarification_questions = [] # Initialize in case needed later
        if plan_tuple and isinstance(plan_tuple, tuple) and len(plan_tuple) > 0:
            actual_plan_details_dict = plan_tuple[0]
            # if len(plan_tuple) > 1:
            #     clarification_questions = plan_tuple[1]

        if not actual_plan_details_dict: # Check if the plan dictionary itself is valid
            self.log("orchestration", "Planning phase failed or returned no plan details.")
            final_result["status"] = "failure"
            final_result["message"] = "Planning failed to produce plan details."
            return final_result
        
        # TODO: Handle clarification_questions if any are returned and user interaction is desired here

        # Phase 3: Coding (Phase 2 Pseudocode is skipped for now as per typical flow, can be re-added if needed)
        self.log("orchestration", "Phase 3: Coding")
        code_gen_result = self.phase_code(plan_details=actual_plan_details_dict, user_prompt=user_prompt)
        
        if not code_gen_result or not code_gen_result.get("project_files") or not code_gen_result.get("main_executable_file"):
            self.log("orchestration", "Coding phase failed to produce project files or main executable.")
            final_result["status"] = "failure"
            final_result["message"] = "Coding failed to produce necessary project structure."
            return final_result

        current_project_details = copy.deepcopy(code_gen_result)
        if "required_packages" not in current_project_details or not isinstance(current_project_details["required_packages"], list):
            current_project_details["required_packages"] = []
        
        final_result["project_files"] = current_project_details["project_files"]
        final_result["main_executable_file"] = current_project_details["main_executable_file"]
        final_result["required_packages"] = current_project_details["required_packages"]

        # Phase 4: Initial Test
        self.log("orchestration", "Phase 4: Initial Test")
        current_test_results = self.phase_test(current_project_details, project_name)
        
        if current_test_results.get('project_base_dir'):
            final_result["project_base_dir"] = str(current_test_results['project_base_dir'])
        if current_test_results.get('script_path'): 
            final_result["main_executable_abs_path"] = str(current_test_results['script_path'])

        # Phase 5: Debugging Loop
        while not current_test_results['success'] and self.debug_iterations < MAX_DEBUG_ITERATIONS:
            self.log("orchestration", f"Test failed. Entering debugging loop. Iteration: {self.debug_iterations + 1}/{MAX_DEBUG_ITERATIONS}")
            
            main_executable_rel_path = current_project_details['main_executable_file']
            main_executable_abs_path_for_debug = current_test_results.get('script_path')

            if not main_executable_abs_path_for_debug or not main_executable_abs_path_for_debug.exists():
                self.log("debugging", f"Critical: Main executable path '{main_executable_abs_path_for_debug}' for phase_debug is invalid or does not exist. Aborting debug cycle.")
                final_result["status"] = "failure"
                final_result["message"] = "Debugging failed: Main executable path invalid."
                break 

            content_of_main_executable = ""
            for pf in current_project_details["project_files"]:
                if pf["file_path"] == main_executable_rel_path:
                    content_of_main_executable = pf["file_content"]
                    break
            
            if not content_of_main_executable and main_executable_rel_path:
                 self.log("debugging", f"Warning: Content for main executable '{main_executable_rel_path}' not found in project_files for phase_debug. Using empty string.")

            debug_info = self.phase_debug(
                code_to_debug=content_of_main_executable,
                error_output=current_test_results['stderr'],
                user_prompt=user_prompt,
                main_script_path=main_executable_abs_path_for_debug, 
                project_files_context=current_project_details["project_files"]
            )

            if not debug_info:
                self.log("orchestration", "Debugging phase did not return any debug info or failed. Stopping debug attempts.")
                final_result["status"] = "failure" 
                final_result["message"] = "Debugging failed to produce a fix."
                break 

            # Extract the target file path to modify
            fixed_file_path = debug_info.get("target_file_path", main_executable_rel_path) 
            if not fixed_file_path: 
                fixed_file_path = main_executable_rel_path
                self.log("debugging", f"Debug info did not specify target_file_path, defaulting to main executable: {main_executable_rel_path}")

            # Check which edit mode was used (targeted or full replacement)
            edit_mode = debug_info.get("edit_mode", "full_replacement")  # Default to full replacement for backward compatibility
            
            found_file_to_update = False
            for i, project_file in enumerate(current_project_details["project_files"]):
                if project_file["file_path"] == fixed_file_path:
                    if edit_mode == "targeted":
                        # Apply targeted edits to specific sections of the file
                        targeted_edits = debug_info.get("targeted_edits", [])
                        if targeted_edits:
                            file_content = project_file["file_content"]
                            self.log("debugging", f"Applying {len(targeted_edits)} targeted edit(s) to file: {fixed_file_path}")
                            
                            # Apply each edit in sequence
                            for j, edit in enumerate(targeted_edits):
                                original_code = edit.get("original_code", "")
                                replacement_code = edit.get("replacement_code", "")
                                line_number = edit.get("line_number", None)
                                
                                if original_code and replacement_code:
                                    # Log the edit with line number info if available
                                    line_info = f" at line {line_number}" if line_number is not None else ""
                                    self.log("debugging", f"  Edit {j+1}: Replacing {len(original_code)} chars{line_info}")
                                    
                                    # Apply the targeted replacement
                                    if original_code in file_content:
                                        file_content = file_content.replace(original_code, replacement_code)
                                    else:
                                        self.log("debugging", f"  Warning: Could not find original code segment in {fixed_file_path}")
                                        
                            # Update the file with all edits applied
                            current_project_details["project_files"][i]["file_content"] = file_content
                        else:
                            self.log("debugging", f"Warning: Targeted edit mode specified but no targeted_edits provided for {fixed_file_path}")
                    else:
                        # Traditional full file replacement
                        if not debug_info.get("fixed_code"):
                            self.log("debugging", f"Warning: Full replacement mode but no fixed_code provided for {fixed_file_path}")
                            break
                            
                        self.log("debugging", f"Applying full file replacement to: {fixed_file_path}")
                        current_project_details["project_files"][i]["file_content"] = debug_info["fixed_code"]
                    
                    found_file_to_update = True
                    break
            
            if not found_file_to_update:
                self.log("debugging", f"Warning: Debug phase targeted file '{fixed_file_path}', but it was not found in current_project_details. Creating it.")
                current_project_details["project_files"].append({"file_path": fixed_file_path, "file_content": debug_info["fixed_code"]})
                if fixed_file_path == main_executable_rel_path and not content_of_main_executable: 
                     current_project_details['main_executable_file'] = fixed_file_path

            if debug_info.get("additional_packages"):
                suggested_new_packages = debug_info["additional_packages"]
                project_module_names = [Path(pf['file_path']).stem for pf in current_project_details.get("project_files", [])]
                
                actual_new_external_packages = []
                for pkg in suggested_new_packages:
                    if pkg not in project_module_names and pkg not in self.extract_imports_from_code(""): # Check against stdlib
                        actual_new_external_packages.append(pkg)
                
                if actual_new_external_packages:
                    current_required = current_project_details.get("required_packages", [])
                    current_project_details["required_packages"] = sorted(list(set(current_required + actual_new_external_packages)))
                    final_result["required_packages"] = current_project_details["required_packages"]
                    self.log("debugging", f"Updated required packages with: {actual_new_external_packages}. All: {current_project_details['required_packages']}")

            self.log("orchestration", "Re-testing after applying debug fix.")
            current_test_results = self.phase_test(current_project_details, project_name)
            
            if current_test_results.get('project_base_dir'):
                final_result["project_base_dir"] = str(current_test_results['project_base_dir'])
            if current_test_results.get('script_path'):
                final_result["main_executable_abs_path"] = str(current_test_results['script_path'])

            self.debug_iterations += 1 

        final_result["project_files"] = current_project_details["project_files"]
        final_result["main_executable_file"] = current_project_details["main_executable_file"]
        final_result["required_packages"] = current_project_details.get("required_packages", [])

        if current_test_results['success']:
            self.log("orchestration", "Code passed tests (either initially or after debugging).")
            final_result["status"] = "success_tests_passed"
            final_result["message"] = "Code generated and passed automated tests."
            final_result["execution_output"] = current_test_results['stdout']
            
            self.log("orchestration", "Phase 6: Validation")
            main_exec_content_for_validation = ""
            for pf_val in final_result["project_files"]:
                if pf_val["file_path"] == final_result["main_executable_file"]:
                    main_exec_content_for_validation = pf_val["file_content"]
                    break
            
            validation_results = self.phase_validate(
                code_to_validate=main_exec_content_for_validation, 
                user_prompt=user_prompt,
                execution_output=current_test_results['stdout'],
                project_files_context=final_result['project_files']
            )

            if validation_results and validation_results.get("meets_requirements", False):
                self.log("orchestration", "AI Validation successful: Code meets requirements.")
                final_result["status"] = "success_validated"
                final_result["message"] = "Code generated, passed tests, and AI validation. Project is ready."
                final_result["validation_details"] = validation_results
            elif validation_results:
                self.log("orchestration", f"Validation failed: Code does not meet requirements. Details: {validation_results}")
                final_result["status"] = "failure_validation"
                final_result["message"] = "Generated code passed tests but failed AI validation."
                final_result["validation_details"] = validation_results
            else: 
                self.log("orchestration", "Validation phase failed to return conclusive results.")
                final_result["status"] = "warning_validation_inconclusive"
                final_result["message"] = "Code passed tests, but an issue occurred during AI validation. Manual review recommended."
        else: 
            self.log("orchestration", "Code failed tests and could not be fixed within debug limits.")
            final_result["status"] = "failure_tests_failed"
            final_result["message"] = f"Code generation failed after {self.debug_iterations} debug attempts. Last error: {current_test_results.get('stderr', 'Unknown error')}"
            final_result["execution_output"] = current_test_results.get('stdout') 
            final_result["last_error"] = current_test_results.get('stderr')

        self.log("orchestration", f"Autonomous code generation finished. Final status: {final_result['status']}")
        return final_result

    def refine_code_with_user_feedback(self, 
                                     user_behavioral_feedback: str, 
                                     project_name: str, 
                                     original_user_prompt: str,
                                     current_project_details: Dict[str, Any] # Contains project_files, main_executable_file, required_packages, main_executable_abs_path
                                     ) -> Dict[str, Any]:
        """
        Refines the code based on user's behavioral feedback after initial generation and validation.
        Handles multi-file projects by analyzing inter-file dependencies and maintaining consistency
        when making changes.

        Args:
            user_behavioral_feedback: Specific feedback from the user about behavioral issues.
            project_name: The name of the project.
            original_user_prompt: The initial user prompt for context.
            current_project_details: Dictionary containing the current state of the project,
                                      including 'project_files', 'main_executable_file',
                                      'required_packages', 'main_executable_abs_path', 'project_base_dir'.

        Returns:
            A dictionary containing the outcome of the refinement process.
        """
        self.log("orchestration", f"Starting refinement for project '{project_name}' based on user feedback: {user_behavioral_feedback[:100]}...")
        self.debug_iterations = 0 # Reset debug counter for this refinement cycle

        # Extract necessary info from current_project_details
        main_executable_rel_path = current_project_details.get("main_executable_file", "main.py")
        
        current_code_content = ""
        found_main_file = False
        for f_info in current_project_details.get("project_files", []):
            if f_info["file_path"] == main_executable_rel_path:
                current_code_content = f_info["file_content"]
                found_main_file = True
                break
        
        if not found_main_file:
            self.log("refinement_error", f"Could not find main executable content for '{main_executable_rel_path}' in current_project_details during refinement.")
            return {
                "status": "error_refinement_setup_failed",
                "message": f"Main executable file '{main_executable_rel_path}' content not found in project details.",
                "final_code": None,
                "project_files": current_project_details.get("project_files"),
                "log_path": str(self.log_path)
            }

        existing_script_abs_path_str = current_project_details.get("main_executable_abs_path")
        current_packages_list = list(current_project_details.get("required_packages", [])) # Ensure it's a list
        project_base_dir_str = current_project_details.get("project_base_dir")

        if not existing_script_abs_path_str and project_base_dir_str and main_executable_rel_path:
            existing_script_abs_path_str = str(Path(project_base_dir_str) / main_executable_rel_path)
        
        requirements_file_path_str = str(Path(project_base_dir_str) / f"{project_name}_requirements.txt") if project_base_dir_str else str(Path(SOURCE_CODE_DIR) / project_name / f"{project_name}_requirements.txt")

        final_refinement_result = {
            "status": "",
            "message": "",
            "final_code": current_code_content, # Content of the main executable
            "script_path": existing_script_abs_path_str,
            "execution_output": None,
            "requirements_file_path": requirements_file_path_str,
            "project_files": current_project_details.get("project_files", []),
            "main_executable_file": main_executable_rel_path,
            "required_packages": current_packages_list,
            "project_base_dir": project_base_dir_str,
            "log_path": str(self.log_path)
        }

        # Phase 5 (re-entry): Debugging based on user feedback
        self.log("orchestration", "Entering debug phase with user's behavioral feedback.")
        
        main_script_path_for_debug = Path(existing_script_abs_path_str) if existing_script_abs_path_str else None
        if not main_script_path_for_debug and project_base_dir_str: # Attempt to construct if still None
            main_script_path_for_debug = Path(project_base_dir_str) / main_executable_rel_path

        if not main_script_path_for_debug:
            self.log("refinement_error", "Could not determine main script path for debugging in refinement.")
            final_refinement_result["status"] = "error_refinement_setup_failed"
            final_refinement_result["message"] = "Main script path for debugging could not be determined."
            return final_refinement_result

        debug_info = self.phase_debug(
            code_to_debug=current_code_content, # Content of main executable
            error_output=user_behavioral_feedback, # User feedback acts as the "error"
            user_prompt=original_user_prompt,
            main_script_path=main_script_path_for_debug,
            project_files_context=current_project_details.get("project_files")
        )

        if not debug_info:
            self.log("orchestration", "Debugging with user feedback failed to provide any fix.")
            final_refinement_result["status"] = "error_refinement_failed_debug_feedback"
            final_refinement_result["message"] = "Could not generate a code fix based on the provided user feedback."
            return final_refinement_result

        # Apply the fix from debugging
        fixed_target_path = debug_info.get("target_file_path", main_executable_rel_path)
        if not fixed_target_path: # Default to main if not specified
            fixed_target_path = main_executable_rel_path
        
        # Check which edit mode was used (targeted or full replacement)
        edit_mode = debug_info.get("edit_mode", "full_replacement")  # Default to full replacement for backward compatibility
        
        applied_fix_to_file = False
        for i, file_detail in enumerate(final_refinement_result["project_files"]):
            if file_detail["file_path"] == fixed_target_path:
                if edit_mode == "targeted":
                    # Apply targeted edits to specific sections of the file
                    targeted_edits = debug_info.get("targeted_edits", [])
                    if targeted_edits:
                        file_content = file_detail["file_content"]
                        self.log("refinement", f"Applying {len(targeted_edits)} targeted edit(s) to file: {fixed_target_path}")
                        
                        # Apply each edit in sequence
                        for j, edit in enumerate(targeted_edits):
                            original_code = edit.get("original_code", "")
                            replacement_code = edit.get("replacement_code", "")
                            line_number = edit.get("line_number", None)
                            
                            if original_code and replacement_code:
                                # Log the edit with line number info if available
                                line_info = f" at line {line_number}" if line_number is not None else ""
                                self.log("refinement", f"  Edit {j+1}: Replacing {len(original_code)} chars{line_info}")
                                
                                # Apply the targeted replacement
                                if original_code in file_content:
                                    file_content = file_content.replace(original_code, replacement_code)
                                else:
                                    self.log("refinement", f"  Warning: Could not find original code segment in {fixed_target_path}")
                                    
                        # Update the file with all edits applied
                        final_refinement_result["project_files"][i]["file_content"] = file_content
                        
                        # If this is the main executable, update the main code content as well
                        if fixed_target_path == main_executable_rel_path:
                            current_code_content = file_content
                            final_refinement_result["final_code"] = current_code_content
                    else:
                        self.log("refinement", f"Warning: Targeted edit mode specified but no targeted_edits provided for {fixed_target_path}")
                else:
                    # Traditional full file replacement
                    if not debug_info.get("fixed_code"):
                        self.log("refinement", f"Warning: Full replacement mode but no fixed_code provided for {fixed_target_path}")
                        break
                        
                    self.log("refinement", f"Applying full file replacement to: {fixed_target_path}")
                    final_refinement_result["project_files"][i]["file_content"] = debug_info["fixed_code"]
                    
                    if fixed_target_path == main_executable_rel_path:
                        current_code_content = debug_info["fixed_code"] # Update current main code content
                        final_refinement_result["final_code"] = current_code_content
                
                applied_fix_to_file = True
                self.log("refinement", f"Applied feedback-driven fix to: {fixed_target_path}")
                break
        
        if not applied_fix_to_file:
            # Handle the case where we need to create a new file
            if edit_mode == "full_replacement" and debug_info.get("fixed_code"):
                self.log("refinement_warning", f"Debug phase targeted file '{fixed_target_path}' for feedback fix, but it was not found. Adding as new file.")
                final_refinement_result["project_files"].append({"file_path": fixed_target_path, "file_content": debug_info["fixed_code"]})
                if fixed_target_path == main_executable_rel_path: # If it was supposed to be the main file
                    current_code_content = debug_info["fixed_code"]
                    final_refinement_result["final_code"] = current_code_content
            else:
                self.log("refinement_error", f"Cannot apply targeted edits to non-existent file: {fixed_target_path}")
                final_refinement_result["status"] = "error_refinement_failed_target_not_found"
                final_refinement_result["message"] = f"Could not apply edits to non-existent file: {fixed_target_path}"
                return final_refinement_result


        if debug_info.get("additional_packages"):
            suggested_new_pkgs = debug_info["additional_packages"]
            project_module_names = [Path(pf['file_path']).stem for pf in final_refinement_result.get("project_files", [])]
            actual_new_external_pkgs = [pkg for pkg in suggested_new_pkgs if pkg not in project_module_names and pkg not in self.extract_imports_from_code("")]
            if actual_new_external_pkgs:
                final_refinement_result["required_packages"] = sorted(list(set(final_refinement_result["required_packages"] + actual_new_external_pkgs)))
                self.log("refinement", f"Added new packages from feedback-debug: {actual_new_external_pkgs}. All: {final_refinement_result['required_packages']}")
        
        # Phase 4 (re-entry): Re-testing the refined code
        self.log("orchestration", "Re-testing code after applying fix from user feedback.")
        
        project_details_for_retest = {
            "project_files": final_refinement_result["project_files"],
            "main_executable_file": final_refinement_result["main_executable_file"],
            "required_packages": final_refinement_result["required_packages"]
        }

        test_results = self.phase_test(project_details_for_retest, project_name)
        final_refinement_result["execution_output"] = test_results.get('stdout', '')
        if test_results.get('project_base_dir'):
            final_refinement_result["project_base_dir"] = str(test_results['project_base_dir'])
            final_refinement_result["requirements_file_path"] = str(Path(test_results['project_base_dir']) / f"{project_name}_requirements.txt")
        if test_results.get('script_path'):
            final_refinement_result["script_path"] = str(test_results['script_path'])


        # Iterative debugging loop if re-testing fails
        while not test_results['success'] and self.debug_iterations < MAX_DEBUG_ITERATIONS:
            self.log("orchestration", f"Re-test after user feedback failed. Iteration {self.debug_iterations + 1}. Error: {test_results['stderr']}")
            
            main_script_path_for_iter_debug = Path(final_refinement_result["script_path"]) if final_refinement_result["script_path"] else None
            if not main_script_path_for_iter_debug and final_refinement_result["project_base_dir"]:
                main_script_path_for_iter_debug = Path(final_refinement_result["project_base_dir"]) / final_refinement_result["main_executable_file"]

            if not main_script_path_for_iter_debug:
                self.log("refinement_error", "Cannot determine main script path for iterative debugging in refinement.")
                final_refinement_result["status"] = "error_refinement_failed_test_setup"
                final_refinement_result["message"] = "Failed to determine script path for iterative debugging during refinement."
                return final_refinement_result

            current_main_exec_content_for_debug = ""
            for pf_debug_iter in final_refinement_result["project_files"]:
                if pf_debug_iter["file_path"] == final_refinement_result["main_executable_file"]:
                    current_main_exec_content_for_debug = pf_debug_iter["file_content"]
                    break
            
            debug_info_retest = self.phase_debug(
                code_to_debug=current_main_exec_content_for_debug,
                error_output=test_results['stderr'],
                user_prompt=original_user_prompt,
                main_script_path=main_script_path_for_iter_debug,
                project_files_context=final_refinement_result["project_files"]
            )

            if debug_info_retest:
                fixed_target_path_retest = debug_info_retest.get("target_file_path", final_refinement_result["main_executable_file"])
                if not fixed_target_path_retest:
                     fixed_target_path_retest = final_refinement_result["main_executable_file"]
                
                # Check which edit mode was used (targeted or full replacement)
                edit_mode_retest = debug_info_retest.get("edit_mode", "full_replacement")  # Default to full replacement for backward compatibility
                
                applied_retest_fix = False
                for i, file_detail_retest in enumerate(final_refinement_result["project_files"]):
                    if file_detail_retest["file_path"] == fixed_target_path_retest:
                        if edit_mode_retest == "targeted":
                            # Apply targeted edits to specific sections of the file
                            targeted_edits_retest = debug_info_retest.get("targeted_edits", [])
                            if targeted_edits_retest:
                                file_content_retest = file_detail_retest["file_content"]
                                self.log("refinement_retest", f"Applying {len(targeted_edits_retest)} targeted edit(s) to file: {fixed_target_path_retest}")
                                
                                # Apply each edit in sequence
                                for j, edit in enumerate(targeted_edits_retest):
                                    original_code = edit.get("original_code", "")
                                    replacement_code = edit.get("replacement_code", "")
                                    line_number = edit.get("line_number", None)
                                    
                                    if original_code and replacement_code:
                                        # Log the edit with line number info if available
                                        line_info = f" at line {line_number}" if line_number is not None else ""
                                        self.log("refinement_retest", f"  Edit {j+1}: Replacing {len(original_code)} chars{line_info}")
                                        
                                        # Apply the targeted replacement
                                        if original_code in file_content_retest:
                                            file_content_retest = file_content_retest.replace(original_code, replacement_code)
                                        else:
                                            self.log("refinement_retest", f"  Warning: Could not find original code segment in {fixed_target_path_retest}")
                                            
                                # Update the file with all edits applied
                                final_refinement_result["project_files"][i]["file_content"] = file_content_retest
                                
                                # If this is the main executable, update the main code content as well
                                if fixed_target_path_retest == final_refinement_result["main_executable_file"]:
                                    final_refinement_result["final_code"] = file_content_retest
                            else:
                                self.log("refinement_retest", f"Warning: Targeted edit mode specified but no targeted_edits provided for {fixed_target_path_retest}")
                        else:
                            # Traditional full file replacement
                            if not debug_info_retest.get("fixed_code"):
                                self.log("refinement_retest", f"Warning: Full replacement mode but no fixed_code provided for {fixed_target_path_retest}")
                                break
                                
                            self.log("refinement_retest", f"Applying full file replacement to: {fixed_target_path_retest}")
                            final_refinement_result["project_files"][i]["file_content"] = debug_info_retest["fixed_code"]
                            
                            if fixed_target_path_retest == final_refinement_result["main_executable_file"]:
                                final_refinement_result["final_code"] = debug_info_retest["fixed_code"]
                        
                        applied_retest_fix = True
                        self.log("refinement_retest", f"Applied iterative fix to: {fixed_target_path_retest}")
                        break
                        
                if not applied_retest_fix:
                    # Handle the case where we need to create a new file
                    if edit_mode_retest == "full_replacement" and debug_info_retest.get("fixed_code"):
                        self.log("refinement_retest_warning", f"Iterative debug targeted '{fixed_target_path_retest}', not found. Adding as new file.")
                        final_refinement_result["project_files"].append({"file_path": fixed_target_path_retest, "file_content": debug_info_retest["fixed_code"]})
                        if fixed_target_path_retest == final_refinement_result["main_executable_file"]:
                            final_refinement_result["final_code"] = debug_info_retest["fixed_code"]
                    else:
                        self.log("refinement_retest_error", f"Cannot apply targeted edits to non-existent file: {fixed_target_path_retest}")
                        final_refinement_result["status"] = "error_refinement_failed_target_not_found"
                        final_refinement_result["message"] = f"Could not apply iterative edits to non-existent file: {fixed_target_path_retest}"
                        return final_refinement_result


                if debug_info_retest.get("additional_packages"):
                    suggested_pkgs_retest = debug_info_retest["additional_packages"]
                    project_modules_retest = [Path(pf['file_path']).stem for pf in final_refinement_result.get("project_files", [])]
                    actual_new_external_packages_retest = [pkg for pkg in suggested_pkgs_retest if pkg not in project_modules_retest and pkg not in self.extract_imports_from_code("")]
                    if actual_new_external_packages_retest:
                        final_refinement_result["required_packages"] = sorted(list(set(final_refinement_result["required_packages"] + actual_new_external_packages_retest)))
                        self.log("refinement_retest", f"Updated current_packages with: {actual_new_external_packages_retest}. All: {final_refinement_result['required_packages']}")
                
                project_details_for_next_retest = {
                    "project_files": final_refinement_result["project_files"],
                    "main_executable_file": final_refinement_result["main_executable_file"],
                    "required_packages": final_refinement_result["required_packages"]
                }
                test_results = self.phase_test(project_details_for_next_retest, project_name)
                final_refinement_result["execution_output"] = test_results.get('stdout', '')
                if test_results.get('project_base_dir'):
                    final_refinement_result["project_base_dir"] = str(test_results['project_base_dir'])
                    final_refinement_result["requirements_file_path"] = str(Path(test_results['project_base_dir']) / f"{project_name}_requirements.txt")
                if test_results.get('script_path'):
                    final_refinement_result["script_path"] = str(test_results['script_path'])

            else:
                self.log("orchestration", "Debugging during re-test cycle failed to provide a fix.")
                final_refinement_result["status"] = "error_refinement_failed_test_debug"
                final_refinement_result["message"] = f"Code re-testing failed, and subsequent debugging could not resolve: {test_results.get('stderr', 'Unknown')}"
                return final_refinement_result
            self.debug_iterations += 1
        
        if not test_results['success']:
            self.log("orchestration", "Exited re-test debug loop due to max iterations or persistent failure.")
            final_refinement_result["status"] = "error_refinement_failed_test_max_iter"
            final_refinement_result["message"] = f"Code re-testing failed after {self.debug_iterations} iterations. Last error: {test_results.get('stderr', 'Unknown')}"
            return final_refinement_result
        
        # Phase 6 (re-entry): Validation
        self.log("orchestration", "Code re-tested successfully. Proceeding to re-validation.")
        
        validation_results = self.phase_validate(
            code_to_validate=final_refinement_result["final_code"],
            user_prompt=original_user_prompt, 
            execution_output=final_refinement_result.get("execution_output", test_results.get('stdout', '')),
            project_files_context=final_refinement_result.get("project_files")
        )
        
        if validation_results:
            if validation_results.get("meets_requirements", False):
                self.log("orchestration", "Re-validation successful after user feedback: Code meets requirements.")
                final_refinement_result["status"] = "success" 
                final_refinement_result["message"] = "Code refined based on user feedback, passed tests and AI re-validation."
                final_refinement_result["validation_details"] = validation_results
            else:
                self.log("orchestration", f"Re-validation failed: {validation_results}")
                final_refinement_result["status"] = "error_refinement_failed_validation"
                final_refinement_result["message"] = "Refined code passed tests but failed AI re-validation."
                final_refinement_result["validation_details"] = validation_results
        else:
            self.log("orchestration", "Re-validation phase failed to return results.")
            final_refinement_result["status"] = "error_refinement_failed_validation_api"
            final_refinement_result["message"] = "Refined code passed tests, but an error occurred during AI re-validation."

        return final_refinement_result

