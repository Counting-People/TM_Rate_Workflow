import requests
import time
import pandas as pd
from collections import defaultdict
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from pathlib import Path

def get_project_summary(project_id, headers):
    """
    Fetch project summary including priority and creation date.
    """
    summary_url = f"https://tasking-manager-production-api.hotosm.org/api/v2/projects/{project_id}/queries/summary/"
    
    try:
        response = requests.get(summary_url, headers=headers)
        response.raise_for_status()
        summary = response.json()
        
        return {
            'priority': summary.get('projectPriority', 'Unknown'),
            'created': summary.get('created', None)
        }
    
    except Exception as e:
        print(f"  Warning: Could not fetch summary for project {project_id}: {e}")
        return {'priority': 'Unknown', 'created': None}


def get_project_details(project_id, headers):
    """
    Fetch detailed project information including imagery.
    """
    details_url = f"https://tasking-manager-production-api.hotosm.org/api/v2/projects/{project_id}/"
    
    params = {
        'as_file': False,
        'abbreviated': False
    }
    
    try:
        response = requests.get(details_url, params=params, headers=headers)
        response.raise_for_status()
        details = response.json()
        return details.get('imagery', 'Unknown')
    
    except Exception as e:
        print(f"  Warning: Could not fetch details for project {project_id}: {e}")
        return 'Unknown'


def get_project_campaigns(project_id, headers):
    """
    Fetch campaign name for a project.
    Returns campaign name string, or 'Unknown Campaign' if not found.
    Response format: {"campaigns": [{"id": 780, "name": "Pakistan Floods 2025"}]}
    """
    url = f"https://tasking-manager-production-api.hotosm.org/api/v2/projects/{project_id}/campaigns/"
    
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()
        
        campaigns_list = data.get('campaigns', [])
        names = [c['name'] for c in campaigns_list if c.get('name')]
        return ', '.join(names) if names else 'Unknown Campaign'
    
    except Exception as e:
        print(f"  Warning: Could not fetch campaigns for project {project_id}: {e}")
        return 'Unknown Campaign'


def get_project_statistics(project_id, headers):
    """
    Fetch detailed statistics for a specific project.
    Returns the total number of tasks.
    """
    stats_url = f"https://tasking-manager-production-api.hotosm.org/api/v2/projects/{project_id}/statistics/"
    
    try:
        response = requests.get(stats_url, headers=headers)
        response.raise_for_status()
        stats = response.json()
        
        # Get total tasks directly from the statistics
        total_tasks = stats.get('totalTasks', 0)
        
        return total_tasks
    
    except Exception as e:
        print(f"  Warning: Could not fetch statistics for project {project_id}: {e}")
        return None


def get_task_completion_statistics(project_id, start_date, end_date, total_tasks, headers):
    """
    Fetch daily task completion statistics for a project over a date range.
    Returns a pandas DataFrame with daily counts and percentages for:
    - mapped (completed) tasks
    - validated tasks
    - bad imagery tasks
    
    Parameters:
    - project_id: Project ID
    - start_date: Start date (YYYY-MM-DD)
    - end_date: End date (YYYY-MM-DD)
    - total_tasks: Total number of tasks in the project
    - headers: Request headers
    
    Returns:
    - DataFrame with columns: mapped, validated, bad_imagery, mapped_pct, validated_pct, bad_imagery_pct
    """
    # Using the correct API endpoint as specified in curl command
    stats_url = "https://tasking-manager-production-api.hotosm.org/api/v2/tasks/statistics/"
    
    params = {
        'startDate': start_date,
        'endDate': end_date,
        'projectId': project_id
    }
    
    try:
        response = requests.get(stats_url, params=params, headers=headers)
        response.raise_for_status()
        data = response.json()
        
        # Extract daily statistics
        # Structure to hold date -> {mapped, validated, bad_imagery}
        daily_data = {}
        
        if isinstance(data, dict):
            # Check for common response formats
            if 'stats' in data:
                for entry in data['stats']:
                    date = entry.get('date')
                    if date:
                        daily_data[date] = {
                            'mapped': entry.get('mapped', 0),
                            'validated': entry.get('validated', 0),
                            'bad_imagery': entry.get('badImagery', 0) or entry.get('bad_imagery', 0)
                        }
            elif 'taskStats' in data:
                for entry in data['taskStats']:
                    date = entry.get('date')
                    if date:
                        daily_data[date] = {
                            'mapped': entry.get('mapped', 0),
                            'validated': entry.get('validated', 0),
                            'bad_imagery': entry.get('badImagery', 0) or entry.get('bad_imagery', 0)
                        }
            # If data is a list of daily entries
            elif isinstance(data, list):
                for entry in data:
                    date = entry.get('date')
                    if date:
                        daily_data[date] = {
                            'mapped': entry.get('mapped', 0),
                            'validated': entry.get('validated', 0),
                            'bad_imagery': entry.get('badImagery', 0) or entry.get('bad_imagery', 0)
                        }
        
        # Convert to DataFrame
        if daily_data:
            df = pd.DataFrame.from_dict(daily_data, orient='index')
            df.index = pd.to_datetime(df.index)
            df = df.sort_index()
            
            # Calculate percentages based on total tasks
            if total_tasks and total_tasks > 0:
                df['mapped_pct'] = (df['mapped'] / total_tasks) * 100
                df['validated_pct'] = (df['validated'] / total_tasks) * 100
                df['bad_imagery_pct'] = (df['bad_imagery'] / total_tasks) * 100
            else:
                df['mapped_pct'] = 0
                df['validated_pct'] = 0
                df['bad_imagery_pct'] = 0
            
            return df
        else:
            # Return empty DataFrame with expected columns
            return pd.DataFrame(columns=['mapped', 'validated', 'bad_imagery', 
                                        'mapped_pct', 'validated_pct', 'bad_imagery_pct'])
    
    except Exception as e:
        print(f"  Warning: Could not fetch task statistics for project {project_id}: {e}")
        return pd.DataFrame(columns=['mapped', 'validated', 'bad_imagery', 
                                    'mapped_pct', 'validated_pct', 'bad_imagery_pct'])


def create_weekly_timeseries(daily_df, total_tasks, week_ending_day='Saturday'):
    """
    Convert daily time series DataFrame to weekly time series.
    Week runs Sunday through Saturday, labeled by the Saturday (end date).
    
    Parameters:
    - daily_df: pandas DataFrame with datetime index and columns for mapped, validated, bad_imagery
    - total_tasks: Total number of tasks in project (for recalculating percentages)
    - week_ending_day: Day that ends the week (default: 'Saturday')
    
    Returns:
    - pandas DataFrame with weekly totals and percentages, indexed by week-ending dates
    """
    if daily_df.empty:
        return pd.DataFrame(columns=['mapped', 'validated', 'bad_imagery', 
                                    'mapped_pct', 'validated_pct', 'bad_imagery_pct'])
    
    # Map day names to ISO weekday numbers (Monday=0, Sunday=6)
    day_map = {
        'Monday': 0, 'Tuesday': 1, 'Wednesday': 2, 'Thursday': 3,
        'Friday': 4, 'Saturday': 5, 'Sunday': 6
    }
    
    week_end_day_num = day_map.get(week_ending_day, 5)  # Default to Saturday (5)
    
    # Create a copy to avoid modifying the original
    df = daily_df.copy()
    
    # Add a column for the week-ending date
    # For Sunday-Saturday weeks with Saturday label:
    df['week_ending'] = df.index.to_series().apply(
        lambda x: x + timedelta(days=(week_end_day_num - x.weekday() + 7) % 7) 
                  if x.weekday() > week_end_day_num 
                  else x + timedelta(days=(week_end_day_num - x.weekday()))
    )
    
    # Group by week_ending and sum the task counts
    weekly = df.groupby('week_ending')[['mapped', 'validated', 'bad_imagery']].sum()
    
    # Calculate weekly percentages based on total tasks
    if total_tasks and total_tasks > 0:
        weekly['mapped_pct'] = (weekly['mapped'] / total_tasks) * 100
        weekly['validated_pct'] = (weekly['validated'] / total_tasks) * 100
        weekly['bad_imagery_pct'] = (weekly['bad_imagery'] / total_tasks) * 100
    else:
        weekly['mapped_pct'] = 0
        weekly['validated_pct'] = 0
        weekly['bad_imagery_pct'] = 0
    
    return weekly


def get_previous_saturday():
    """
    Get the date of the most recent Saturday (the end of the previous week).
    If today is Sunday, returns yesterday. Otherwise returns the most recent past Saturday.
    
    Returns:
    - datetime object representing the most recent Saturday
    """
    today = datetime.now()
    
    # Calculate days since last Saturday (Saturday = 5 in weekday())
    days_since_saturday = (today.weekday() - 5) % 7
    
    # If today is Sunday (days_since_saturday = 2), we want yesterday (Saturday)
    # If today is Monday (days_since_saturday = 3), we want 2 days ago
    # etc.
    if days_since_saturday == 0:
        # Today is Saturday, use last Saturday
        days_back = 7
    else:
        days_back = days_since_saturday
    
    previous_saturday = today - timedelta(days=days_back)
    
    # Set to end of day (23:59:59)
    previous_saturday = previous_saturday.replace(hour=23, minute=59, second=59, microsecond=999999)
    
    return previous_saturday


def get_disaster_response_projects(token=None):
    """
    Fetch disaster response projects from HOT Tasking Manager API.
    Returns a dictionary organized by campaign, with project details and weekly time series.
    Data collection ends at the most recent Saturday (previous week).
    """
    base_url = "https://tasking-manager-production-api.hotosm.org/api/v2"
    
    headers = {
        'accept': 'application/json',
        'Accept-Language': 'en'
    }
    
    if token:
        headers['Authorization'] = f'Token {token}'
    
    # Calculate date range - ending at the most recent Saturday (previous week)
    end_date = get_previous_saturday()
    start_date = end_date - timedelta(days=365)
    
    start_date_str = start_date.strftime('%Y-%m-%d')
    end_date_str = end_date.strftime('%Y-%m-%d')
    
    print(f"Week definition: Sunday through Saturday")
    print(f"Most recent completed week ended: {end_date.strftime('%A, %B %d, %Y')}")
    print(f"Date range for data collection: {start_date_str} to {end_date_str}")
    print()
    
    # Dictionary to hold campaigns
    campaigns = defaultdict(list)
    
    # Fetch projects (paginated)
    page = 1
    max_pages = 20  # Limit to avoid excessive API calls
    
    while page <= max_pages:
        print(f"Fetching projects page {page}...")
        
        url = f"{base_url}/projects/"
        params = {
            'interests': '3',  # Disaster Response
            'page': page,
            'orderBy': 'priority',
            'orderByType': 'DESC'
        }
        
        try:
            response = requests.get(url, headers=headers, params=params)
            response.raise_for_status()
            data = response.json()
            
            results = data.get('results', [])
            
            if not results:
                print(f"  No more results at page {page}")
                break
            
            print(f"  Found {len(results)} projects")
            
            # Process each project
            for idx, project_data in enumerate(results):
                project_id = project_data.get('projectId')
                
                print(f"  Processing Project {project_id}...")
                
                # Get campaign name from dedicated campaigns endpoint
                campaign_name = get_project_campaigns(project_id, headers)
                
                # Get total tasks
                total_tasks = get_project_statistics(project_id, headers)
                
                # Get summary (priority, creation date)
                summary = get_project_summary(project_id, headers)
                
                # Get imagery information
                imagery = get_project_details(project_id, headers)
                
                # Get status from project data
                status = project_data.get('status', 'Unknown')
                
                if total_tasks:
                    # Get daily completions
                    daily_stats = get_task_completion_statistics(
                        project_id, start_date_str, end_date_str, total_tasks, headers
                    )
                    
                    # Convert to weekly (Sunday-Saturday)
                    weekly_stats = create_weekly_timeseries(daily_stats, total_tasks)
                    
                    # Store project data - organized by campaign
                    campaigns[campaign_name].append({
                        'project_id': project_id,
                        'name': project_data.get('name', 'Unknown'),
                        'status': status,
                        'total_tasks': total_tasks,
                        'priority': summary['priority'],
                        'difficulty': project_data.get('difficulty', 'Unknown'),
                        'created': summary['created'],
                        'imagery': imagery,
                        'weekly_stats': weekly_stats
                    })
                
                # Small delay to be kind to API
                time.sleep(0.3)
            
            # Check for more pages
            pagination = data.get('pagination', {})
            if not pagination.get('hasNext', False):
                print(f"  Reached last page ({page})")
                break
            
            page += 1
            time.sleep(1)  # Longer delay between pages
            
        except Exception as e:
            print(f"  Error fetching page {page}: {e}")
            break
    
    return dict(campaigns)


def display_campaigns(campaigns):
    """
    Display summary of campaigns and projects.
    """
    print("\n" + "="*80)
    print("CAMPAIGNS AND PROJECTS")
    print("="*80)
    
    for campaign_name, projects in campaigns.items():
        print(f"\n{campaign_name}")
        print(f"  Projects: {len(projects)}")
        
        for project in projects:
            weeks_count = len(project['weekly_stats']) if not project['weekly_stats'].empty else 0
            print(f"    Project {project['project_id']}: {project['name'][:50]} ({weeks_count} weeks)")


def save_weekly_timeseries_to_csv(campaigns, filename='weekly_task_completions.csv'):
    """
    Save weekly time series data to CSV with one row per project-week.
    Includes campaign name as column B and excludes bad imagery statistics.
    """
    all_data = []
    
    for campaign_name, projects in campaigns.items():
        for project in projects:
            weekly = project['weekly_stats']
            
            if not weekly.empty:
                # Reset index to get week_ending as a column
                weekly_copy = weekly.copy()
                weekly_copy = weekly_copy.reset_index()
                
                # Add project metadata columns - campaign_name as column B
                weekly_copy['campaign_name'] = campaign_name
                weekly_copy['project_id'] = project['project_id']
                weekly_copy['name'] = project.get('name', 'Unknown')
                weekly_copy['status'] = project.get('status', 'Unknown')
                weekly_copy['priority'] = project.get('priority', 'Unknown')
                weekly_copy['difficulty'] = project.get('difficulty', 'Unknown')
                weekly_copy['total_tasks'] = project['total_tasks']
                weekly_copy['created'] = project.get('created', None)
                weekly_copy['imagery'] = project.get('imagery', 'Unknown')
                
                # Calculate daily rates from weekly totals
                # Assuming 7 days per week
                weekly_copy['daily_mapped_rate'] = weekly_copy['mapped'] / 7.0
                weekly_copy['daily_validated_rate'] = weekly_copy['validated'] / 7.0
                
                # Reorder columns - campaign_name as column B
                # Exclude bad_imagery and bad_imagery_pct columns
                cols = ['week_ending', 'campaign_name', 'project_id', 'name', 'status', 'priority', 'difficulty', 
                        'total_tasks', 'created', 'imagery',
                        'mapped', 'validated', 
                        'mapped_pct', 'validated_pct',
                        'daily_mapped_rate', 'daily_validated_rate']
                
                weekly_copy = weekly_copy[cols]
                
                all_data.append(weekly_copy)
    
    if not all_data:
        print("No weekly data to save.")
        return
    
    # Combine all data
    df = pd.concat(all_data, ignore_index=True)
    
    # Sort by project_id and week_ending
    df = df.sort_values(['project_id', 'week_ending'])
    
    # Save to CSV
    df.to_csv(filename, index=False)
    print(f"✅ Campaign-project weekly time series data saved to {filename}")
    print(f"   Total rows: {len(df):,}")
    print(f"   Total campaigns: {df['campaign_name'].nunique()}")
    print(f"   Total projects: {df['project_id'].nunique()}")
    print(f"   Columns: {len(df.columns)}")


def save_most_recent_week_summary(campaigns, filename='weekly_task_completions_recent.csv'):
    """
    Save a summary CSV with only the most recent week's data for each project.
    Includes campaign name as column B, calculations for remaining tasks and days remaining.
    Excludes bad imagery statistics.
    """
    recent_data = []
    
    for campaign_name, projects in campaigns.items():
        for project in projects:
            weekly = project['weekly_stats']
            
            if not weekly.empty:
                # Get the most recent week
                weekly_copy = weekly.copy()
                weekly_copy = weekly_copy.reset_index()
                weekly_copy['week_ending'] = pd.to_datetime(weekly_copy['week_ending'])
                
                # Sort by week_ending and get last row
                weekly_copy = weekly_copy.sort_values('week_ending')
                most_recent = weekly_copy.iloc[-1].copy()
                
                # Calculate cumulative values up to most recent week
                cumulative_mapped = weekly_copy['mapped'].sum()
                cumulative_validated = weekly_copy['validated'].sum()
                
                total_tasks = project['total_tasks']
                
                # Calculate cumulative percentages
                if total_tasks and total_tasks > 0:
                    cumulative_mapped_pct = (cumulative_mapped / total_tasks) * 100
                    cumulative_validated_pct = (cumulative_validated / total_tasks) * 100
                else:
                    cumulative_mapped_pct = 0
                    cumulative_validated_pct = 0
                
                # Calculate remaining tasks
                remaining_mapped_tasks = total_tasks - cumulative_mapped
                remaining_validated_tasks = total_tasks - cumulative_validated
                
                # Get the most recent daily rates
                # Need to calculate from the last two weeks
                if len(weekly_copy) >= 2:
                    prev_week = weekly_copy.iloc[-2]
                    
                    # Calculate cumulative up to previous week
                    prev_cumulative_mapped = weekly_copy.iloc[:-1]['mapped'].sum()
                    prev_cumulative_validated = weekly_copy.iloc[:-1]['validated'].sum()
                    
                    # Calculate change
                    mapped_change = cumulative_mapped - prev_cumulative_mapped
                    validated_change = cumulative_validated - prev_cumulative_validated
                    
                    # Calculate days between weeks
                    days_diff = (most_recent['week_ending'] - prev_week['week_ending']).days
                    
                    if days_diff > 0:
                        daily_mapped_rate = mapped_change / days_diff
                        daily_validated_rate = validated_change / days_diff
                    else:
                        daily_mapped_rate = 0
                        daily_validated_rate = 0
                else:
                    # Only one week of data, can't calculate rate
                    daily_mapped_rate = 0
                    daily_validated_rate = 0
                
                # Calculate days remaining
                if daily_mapped_rate > 0:
                    days_remaining_mapped = remaining_mapped_tasks / daily_mapped_rate
                else:
                    days_remaining_mapped = None  # Cannot calculate
                
                if daily_validated_rate > 0:
                    days_remaining_validated = remaining_validated_tasks / daily_validated_rate
                else:
                    days_remaining_validated = None  # Cannot calculate
                
                # Find last date with mapping activity
                last_mapped_date = None
                for idx in range(len(weekly_copy) - 1, -1, -1):
                    if weekly_copy.iloc[idx]['mapped'] > 0:
                        last_mapped_date = weekly_copy.iloc[idx]['week_ending']
                        break
                
                # Find last date with validation activity
                last_validated_date = None
                for idx in range(len(weekly_copy) - 1, -1, -1):
                    if weekly_copy.iloc[idx]['validated'] > 0:
                        last_validated_date = weekly_copy.iloc[idx]['week_ending']
                        break
                
                # Create summary record - campaign_name as column B
                record = {
                    'week_ending': most_recent['week_ending'],
                    'campaign_name': campaign_name,
                    'project_id': project['project_id'],
                    'name': project.get('name', 'Unknown'),
                    'status': project.get('status', 'Unknown'),
                    'priority': project.get('priority', 'Unknown'),
                    'difficulty': project.get('difficulty', 'Unknown'),
                    'total_tasks': total_tasks,
                    'created': project.get('created', None),
                    'imagery': project.get('imagery', 'Unknown'),
                    # Last activity dates
                    'last_mapped_date': last_mapped_date,
                    'last_validated_date': last_validated_date,
                    # Cumulative stats
                    'cumulative_mapped': cumulative_mapped,
                    'cumulative_validated': cumulative_validated,
                    'cumulative_mapped_pct': cumulative_mapped_pct,
                    'cumulative_validated_pct': cumulative_validated_pct,
                    # Remaining tasks
                    'remaining_mapped_tasks': remaining_mapped_tasks,
                    'remaining_validated_tasks': remaining_validated_tasks,
                    # Daily rates
                    'daily_mapped_rate': daily_mapped_rate,
                    'daily_validated_rate': daily_validated_rate,
                    # Days remaining
                    'days_remaining_mapped': days_remaining_mapped,
                    'days_remaining_validated': days_remaining_validated
                }
                
                recent_data.append(record)
    
    if not recent_data:
        print("No recent week data to save.")
        return
    
    # Create DataFrame
    df = pd.DataFrame(recent_data)
    
    # Sort by project_id
    df = df.sort_values('project_id')
    
    # Save to CSV
    df.to_csv(filename, index=False)
    print(f"✅ Most recent week summary saved to {filename}")
    print(f"   Total campaigns: {df['campaign_name'].nunique()}")
    print(f"   Total projects: {len(df):,}")
    print(f"   Columns: {len(df.columns)}")


def create_project_plots(campaigns, output_dir='plots'):
    """
    Create plots for each campaign showing all projects on the same graph.
    Each project uses a different marker symbol while maintaining green (mapped) and blue (validated) colors.
    X-axis: week_ending
    Y-axis: cumulative_mapped_pct (green) and cumulative_validated_pct (blue)
    
    Parameters:
    - campaigns: Dictionary of campaign names to project lists
    - output_dir: Directory to save plots
    """
    # Create output directory if it doesn't exist
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    
    # Different marker styles to use for different projects
    markers = ['o', 's', '^', 'D', 'v', '<', '>', 'p', '*', 'h', 'H', '+', 'x', 'd', '|', '_']
    
    plot_count = 0
    
    for campaign_name, projects in campaigns.items():
        try:
            # Create a safe filename - handle None campaign names
            display_campaign = campaign_name if campaign_name else "Unknown_Campaign"
            safe_campaign = "".join(c for c in display_campaign if c.isalnum() or c in (' ', '-', '_')).strip()
            safe_campaign = safe_campaign.replace(' ', '_')
            if not safe_campaign:  # If result is empty after cleaning
                safe_campaign = "Unknown_Campaign"
            
            # Create figure for this campaign
            fig, ax = plt.subplots(figsize=(14, 8))
            
            # Track if we plotted any projects
            projects_plotted = 0
            
            # Plot each project with a different marker
            for idx, project in enumerate(projects):
                weekly = project['weekly_stats']
                
                if weekly.empty:
                    continue
                
                # Calculate cumulative values
                cumulative_mapped = weekly['mapped'].cumsum()
                cumulative_validated = weekly['validated'].cumsum()
                
                total_tasks = project['total_tasks']
                if not total_tasks or total_tasks <= 0:
                    continue  # Skip if no tasks
                
                cumulative_mapped_pct = (cumulative_mapped / total_tasks) * 100
                cumulative_validated_pct = (cumulative_validated / total_tasks) * 100
                
                # Get marker style (cycle through if we have more projects than markers)
                marker_style = markers[idx % len(markers)]
                
                # Create labels with project ID and abbreviated name
                project_name = project.get('name', 'Unknown')
                # Truncate name if too long
                if len(project_name) > 30:
                    project_name = project_name[:27] + '...'
                
                mapped_label = f"P{project['project_id']}: {project_name} (Mapped)"
                validated_label = f"P{project['project_id']}: {project_name} (Validated)"
                
                # Plot data
                ax.plot(weekly.index, cumulative_mapped_pct, 
                       color='green', linewidth=2, label=mapped_label, 
                       marker=marker_style, markersize=6, alpha=0.8)
                ax.plot(weekly.index, cumulative_validated_pct, 
                       color='blue', linewidth=2, label=validated_label, 
                       marker=marker_style, markersize=6, alpha=0.8)
                
                projects_plotted += 1
            
            # Only save the plot if we actually plotted something
            if projects_plotted == 0:
                plt.close()
                continue
            
            # Formatting
            ax.set_xlabel('Week Ending (Saturday)', fontsize=12, fontweight='bold')
            ax.set_ylabel('Cumulative Percentage (%)', fontsize=12, fontweight='bold')
            
            title = f"{display_campaign}\nAll Projects Cumulative Progress"
            ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
            
            # Grid
            ax.grid(True, alpha=0.3, linestyle='--')
            
            # Legend - place outside plot if many projects
            if projects_plotted > 3:
                ax.legend(bbox_to_anchor=(1.05, 1), loc='upper left', 
                         frameon=True, shadow=True, fontsize=9)
            else:
                ax.legend(loc='upper left', frameon=True, shadow=True, fontsize=9)
            
            # Format x-axis dates
            ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
            ax.xaxis.set_major_locator(mdates.WeekdayLocator(interval=2))
            plt.xticks(rotation=45, ha='right')
            
            # Set y-axis to 0-100%
            ax.set_ylim(0, 100)
            
            # Tight layout
            plt.tight_layout()
            
            # Save figure
            filename = f"{safe_campaign}_All_Projects.png"
            filepath = Path(output_dir) / filename
            plt.savefig(filepath, dpi=150, bbox_inches='tight')
            plt.close()
            
            plot_count += 1
            print(f"  Created plot: {filename} ({projects_plotted} projects)")
            
        except Exception as e:
            campaign_display = campaign_name if campaign_name else "Unknown"
            print(f"  Warning: Could not create plot for {campaign_display}: {e}")
            continue
    
    print(f"\n✅ Created {plot_count} campaign plots in '{output_dir}' directory")


if __name__ == "__main__":
    import os
    
    # Your authentication token
    # IMPORTANT: Keep this token secure! Don't share it publicly
    TOKEN = "TmpNM016UXdNdy5hY1dGNFEuRlBSY3cwS2FDcE5SUWtRU2hWd3l2SnRGWTZJ"
    
    # Set output directory
    output_dir = r"I:\BSayer\HOT\ProjTracker"
    
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
    
    print(f"Output directory: {output_dir}")
    print("=" * 80)
    
    # Fetch and organize data
    campaigns = get_disaster_response_projects(token=TOKEN)
    
    # Display results
    display_campaigns(campaigns)
    
    # Save campaign-project level weekly time series data
    output_file = os.path.join(output_dir, 'weekly_task_completions.csv')
    save_weekly_timeseries_to_csv(campaigns, filename=output_file)
    
    # Save most recent week summary with campaign_name and remaining tasks calculations
    recent_file = os.path.join(output_dir, 'weekly_task_completions_recent.csv')
    save_most_recent_week_summary(campaigns, filename=recent_file)
    
    # Create plots directory
    plots_dir = os.path.join(output_dir, 'plots')
    print(f"\n{'='*80}")
    print("CREATING PLOTS")
    print("="*80)
    create_project_plots(campaigns, output_dir=plots_dir)
    
    # Summary statistics
    total_projects = sum(len(projects) for projects in campaigns.values())
    total_tasks = sum(
        project['total_tasks'] 
        for projects in campaigns.values() 
        for project in projects
    )
    
    # Calculate total completions across all projects
    total_mapped = 0
    total_validated = 0
    total_bad_imagery = 0
    
    for projects in campaigns.values():
        for project in projects:
            if not project['weekly_stats'].empty:
                total_mapped += project['weekly_stats']['mapped'].sum()
                total_validated += project['weekly_stats']['validated'].sum()
                total_bad_imagery += project['weekly_stats']['bad_imagery'].sum()
    
    print("\n" + "="*80)
    print("SUMMARY")
    print("="*80)
    print(f"Total Campaigns: {len(campaigns)}")
    print(f"Total Projects: {total_projects}")
    print(f"Total Tasks: {total_tasks:,}")
    print(f"\nTask Completions (past year):")
    print(f"  Mapped: {int(total_mapped):,} ({total_mapped/total_tasks*100:.1f}% of total tasks)")
    print(f"  Validated: {int(total_validated):,} ({total_validated/total_tasks*100:.1f}% of total tasks)")
    print(f"  Bad Imagery: {int(total_bad_imagery):,} ({total_bad_imagery/total_tasks*100:.1f}% of total tasks)")
    
    print(f"\n✅ Results saved to: {output_file}")
    print(f"✅ Recent week summary saved to: {recent_file}")
    print(f"✅ Plots saved to: {plots_dir}")
