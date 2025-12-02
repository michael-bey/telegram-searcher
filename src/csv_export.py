import csv
import os
from datetime import datetime
from typing import List

from .searcher import DiscoveredGroup


def export_to_csv(groups: List[DiscoveredGroup], output_dir: str = "./data") -> str:
    """Export discovered groups to CSV file.
    
    Args:
        groups: List of discovered groups to export
        output_dir: Directory to save CSV file
        
    Returns:
        Path to the created CSV file
    """
    os.makedirs(output_dir, exist_ok=True)
    
    # Create filename with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"discovered_groups_{timestamp}.csv"
    filepath = os.path.join(output_dir, filename)
    
    with open(filepath, "w", newline="", encoding="utf-8") as csvfile:
        fieldnames = ["Title", "Link", "Type", "Members", "Scam Score", "Description"]
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        
        writer.writeheader()
        for group in groups:
            writer.writerow({
                "Title": group.title,
                "Link": group.link or "",
                "Type": group.chat_type,
                "Members": group.member_count or "",
                "Scam Score": f"{group.scam_score:.2f}",
                "Description": (group.description or "")[:500],  # Truncate long descriptions
            })
    
    return filepath

