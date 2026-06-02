#!/usr/bin/env python3

import os
import shutil
import json
import logging
import argparse
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple


class FileOrganizer:
    """Main FileOrganizer class handling file organization logic."""
    # Default configuration embedded to avoid external config.json requirement
    DEFAULT_CONFIG = {
        "extensions": {
            "Images": ["jpg", "jpeg", "png", "gif", "bmp", "svg", "webp", "ico"],
            "Documents": ["pdf", "doc", "docx", "txt", "xls", "xlsx", "ppt", "pptx"],
            "Videos": ["mp4", "avi", "mkv", "mov", "wmv", "flv", "webm"],
            "Audio": ["mp3", "wav", "flac", "aac", "ogg", "m4a", "wma"],
            "Archives": ["zip", "rar", "7z", "tar", "gz", "bz2", "iso"],
            "Code": ["py", "js", "java", "cpp", "c", "html", "css", "json", "xml"],
            "Executables": ["exe", "bat", "sh", "cmd", "msi", "app"],
            "Folders": ["folder"]
        },
        "default_category": "Other",
        "exclude_files": [".DS_Store", "Thumbs.db"],
        "create_empty_folders": False,
        "log_directory": "logs"
    }

    def __init__(self, config_path: str = "config.json"):
        """Initialize FileOrganizer with configuration.

        The logger is set up first so configuration-loading can safely log warnings.
        If the provided config file is missing, the embedded DEFAULT_CONFIG is used.
        """
        self.logger = self._setup_logger()
        try:
            self.config = self._load_config(config_path)
        except Exception:
            # If config is invalid, fall back to default
            self.logger.warning("Falling back to embedded default configuration.")
            self.config = self.DEFAULT_CONFIG

        self.dry_run = False
        self.moved_files: List[Tuple[str, str]] = []
        self.skipped_files: List[str] = []
        self.collisions: List[Tuple[str, str]] = []
    
    def _load_config(self, config_path: str) -> Dict:
        """Load configuration from JSON file or return default when missing.

        Raises JSONDecodeError if the file exists but contains invalid JSON.
        """
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except json.JSONDecodeError:
                self.logger.error(f"Invalid JSON in config file: {config_path}")
                raise
        else:
            self.logger.warning(f"Config file not found: {config_path} — using embedded defaults")
            return self.DEFAULT_CONFIG
    
    def _setup_logger(self) -> logging.Logger:
        """Setup logging configuration."""
        logger = logging.getLogger(__name__)
        logger.setLevel(logging.DEBUG)
        
        # Create logs directory if it doesn't exist
        logs_dir = "logs"
        Path(logs_dir).mkdir(exist_ok=True)
        
        # File handler
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = os.path.join(logs_dir, f"fileorganizer_{timestamp}.log")
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.DEBUG)
        
        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        
        # Formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        file_handler.setFormatter(formatter)
        console_handler.setFormatter(formatter)
        
        logger.addHandler(file_handler)
        logger.addHandler(console_handler)
        
        return logger
    
    def _get_file_extension(self, filename: str) -> str:
        """Extract file extension (without dot)."""
        _, ext = os.path.splitext(filename)
        return ext.lower().lstrip('.')
    
    def _get_category(self, extension: str) -> str:
        """Get category folder name for file extension."""
        extension_map = self.config.get("extensions", {})
        
        for category, extensions in extension_map.items():
            if extension in extensions:
                return category
        
        # Default to 'Other' if not found
        return self.config.get("default_category", "Other")
    
    def _handle_collision(self, destination_path: str) -> str:
        """
        Handle filename collisions by adding a number.
        
        Args:
            destination_path: Original destination path
            
        Returns:
            Modified path with collision handling
        """
        if not os.path.exists(destination_path):
            return destination_path
        
        self.logger.warning(f"Collision detected: {destination_path}")
        
        base, ext = os.path.splitext(destination_path)
        counter = 1
        
        while os.path.exists(f"{base}_{counter}{ext}"):
            counter += 1
        
        new_path = f"{base}_{counter}{ext}"
        self.collisions.append((destination_path, new_path))
        self.logger.info(f"Renamed to: {new_path}")
        
        return new_path
    
    def _move_file(self, source: str, destination: str) -> bool:
        """
        Move file from source to destination.
        
        Args:
            source: Source file path
            destination: Destination file path
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if self.dry_run:
                self.logger.info(f"[DRY-RUN] Would move: {source} -> {destination}")
                self.moved_files.append((source, destination))
                return True
            
            # Create destination directory if it doesn't exist
            dest_dir = os.path.dirname(destination)
            os.makedirs(dest_dir, exist_ok=True)
            
            # Handle collision
            destination = self._handle_collision(destination)
            
            # Move the file
            shutil.move(source, destination)
            self.logger.info(f"Moved: {source} -> {destination}")
            self.moved_files.append((source, destination))
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to move {source}: {str(e)}")
            self.skipped_files.append(source)
            return False
    
    def organize(self, source_directory: str) -> Dict:
        """
        Organize files in directory by extension.
        
        Args:
            source_directory: Directory to organize
            
        Returns:
            Dictionary with organization statistics
        """
        if not os.path.isdir(source_directory):
            self.logger.error(f"Invalid directory: {source_directory}")
            raise ValueError(f"Directory not found: {source_directory}")
        
        self.logger.info(f"Starting organization of: {source_directory}")
        self.logger.info(f"Dry-run mode: {self.dry_run}")
        
        total_files = 0
        
        # Iterate through files in directory
        for filename in os.listdir(source_directory):
            file_path = os.path.join(source_directory, filename)
            
            # Skip directories
            if os.path.isdir(file_path):
                self.logger.debug(f"Skipped directory: {filename}")
                continue
            
            total_files += 1
            
            # Get file extension and category
            extension = self._get_file_extension(filename)
            if not extension:
                category = self.config.get("default_category", "Other")
            else:
                category = self._get_category(extension)
            
            # Create destination path
            destination_path = os.path.join(source_directory, category, filename)
            
            # Move file
            self._move_file(file_path, destination_path)
        
        # Prepare results
        results = {
            "source_directory": source_directory,
            "dry_run": self.dry_run,
            "total_files_scanned": total_files,
            "files_moved": len(self.moved_files),
            "files_skipped": len(self.skipped_files),
            "collisions_handled": len(self.collisions),
            "timestamp": datetime.now().isoformat()
        }
        
        self.logger.info(f"Organization complete: {results['files_moved']}/{total_files} files moved")
        
        return results
    
    def print_summary(self, results: Dict) -> None:
        """Print organization summary."""
        print("\n" + "="*60)
        print("FILE ORGANIZER - SUMMARY")
        print("="*60)
        print(f"Directory: {results['source_directory']}")
        print(f"Dry-run Mode: {'YES' if results['dry_run'] else 'NO'}")
        print(f"Total Files Scanned: {results['total_files_scanned']}")
        print(f"Files Moved: {results['files_moved']}")
        print(f"Files Skipped: {results['files_skipped']}")
        print(f"Collisions Handled: {results['collisions_handled']}")
        print(f"Timestamp: {results['timestamp']}")
        print("="*60 + "\n")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Organize files in a directory by extension"
    )
    parser.add_argument(
        "directory",
        help="Directory to organize"
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="Path to configuration file (default: config.json)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without moving files"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )
    
    args = parser.parse_args()
    
    try:
        # Create organizer instance
        organizer = FileOrganizer(config_path=args.config)
        organizer.dry_run = args.dry_run
        
        # Run organization
        results = organizer.organize(args.directory)
        
        # Print summary
        organizer.print_summary(results)
        
    except Exception as e:
        print(f"Error: {str(e)}")
        exit(1)


if __name__ == "__main__":
    main()
