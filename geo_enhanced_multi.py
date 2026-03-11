import streamlit as st
import pandas as pd
import numpy as np
import folium
import logging
from datetime import datetime, timedelta
from collections import defaultdict
import math

logger = logging.getLogger(__name__)

def wrap_text_by_chars(text, max_chars_per_line=35):
    """
    Aggressive text wrapping that ensures all lines fit within the limit
    """
    if len(text) <= max_chars_per_line:
        return text
    
    # Split by semicolons to preserve participant separations
    participants = text.split('; ')
    lines = []
    
    for participant in participants:
        if len(participant) <= max_chars_per_line:
            lines.append(participant)
        else:
            # Break long participant into multiple lines
            if ' (' in participant:
                # Try to break at name and phone number
                name_part, rest = participant.split(' (', 1)
                phone_part = " (" + rest
                
                # Break name if needed
                if len(name_part) > max_chars_per_line:
                    words = name_part.split()
                    temp_line = ""
                    for word in words:
                        if len(temp_line + " " + word) <= max_chars_per_line:
                            temp_line += " " + word if temp_line else word
                        else:
                            if temp_line:
                                lines.append(temp_line)
                                temp_line = word
                            else:
                                # Break very long word
                                lines.append(word[:max_chars_per_line])
                                temp_line = word[max_chars_per_line:] if len(word) > max_chars_per_line else ""
                    
                    if temp_line:
                        lines.append(temp_line)
                else:
                    lines.append(name_part)
                
                # Add phone part
                if len(phone_part) <= max_chars_per_line:
                    lines.append(phone_part)
                else:
                    # Break phone part
                    words = phone_part.split()
                    temp_line = ""
                    for word in words:
                        if len(temp_line + " " + word) <= max_chars_per_line:
                            temp_line += " " + word if temp_line else word
                        else:
                            if temp_line:
                                lines.append(temp_line)
                                temp_line = word
                            else:
                                lines.append(word[:max_chars_per_line])
                                temp_line = word[max_chars_per_line:] if len(word) > max_chars_per_line else ""
                    
                    if temp_line:
                        lines.append(temp_line)
            else:
                # No parentheses, break at spaces
                words = participant.split()
                temp_line = ""
                for word in words:
                    if len(temp_line + " " + word) <= max_chars_per_line:
                        temp_line += " " + word if temp_line else word
                    else:
                        if temp_line:
                            lines.append(temp_line)
                            temp_line = word
                        else:
                            lines.append(word[:max_chars_per_line])
                            temp_line = word[max_chars_per_line:] if len(word) > max_chars_per_line else ""
                
                if temp_line:
                    lines.append(temp_line)
    
    return "<br>".join(lines)

def format_participant_list(files_with_times, max_chars_per_line=35):
    """
    Format the participant list with smart line breaks
    """
    if not files_with_times:
        return ""
    
    # Join all participants with semicolons
    full_text = "; ".join(files_with_times)
    
    # Apply smart wrapping
    wrapped_text = wrap_text_by_chars(full_text, max_chars_per_line)
    
    return wrapped_text

def plot_enhanced_multi_map(
    df,
    night_start=18,
    night_end=6,
    min_dist_km=5,
    min_time_hr=1,
    number_points=True,
    mode="multi",
    common_locations=None
):
    """
    Enhanced multi-mode map plotting with detailed meeting analysis and tooltips.
    Returns (map_obj, meeting_table)
    """
    required_cols = ['LAT', 'LON', 'Time', 'file_id']
    if not all(col in df.columns for col in required_cols):
        return None, None

    df = df.copy()
    df['LAT'] = pd.to_numeric(df['LAT'], errors='coerce')
    df['LON'] = pd.to_numeric(df['LON'], errors='coerce')

    if df.empty:
        return None, None
    
    # Filter out invalid coordinates and ensure data quality
    df = df[(df['LAT'] != 0) & (df['LON'] != 0) & 
            (df['LAT'].notna()) & (df['LON'].notna()) &
            (df['LAT'] >= 23.5) & (df['LAT'] <= 37.1) &  # Pakistan bounds
            (df['LON'] >= 60.8) & (df['LON'] <= 75.1)]   # Pakistan bounds
    
    if df.empty:
        return None, None
    
    # Convert Time to datetime
    df['dt'] = pd.to_datetime(df['Time'], errors='coerce')
    
    # Add phone number extraction
    df['phone_number'] = df['file_id'].str.replace('.csv', '').str.strip()
    
    # Add participant name
    if 'AName' in df.columns:
        df['participant_name'] = df['AName']
    else:
        df['participant_name'] = df['phone_number']
    
    # Create location key for grouping
    df['loc_key'] = df['LAT'].round(3).astype(str) + ', ' + df['LON'].round(3).astype(str)
    
    # Find valid meetings
    valid_meetings = []
    unique_locations = df['loc_key'].unique()
    
    for loc_key in unique_locations:
        location_data = df[df['loc_key'] == loc_key]
        
        if not location_data.empty:
            # Group by hour to find meetings
            location_data = location_data.copy()  # Create a copy to avoid SettingWithCopyWarning
            location_data['hour'] = location_data['dt'].dt.hour
            unique_hours = location_data['hour'].unique()
            
            for hour in unique_hours:
                hour_data = location_data[location_data['hour'] == hour]
                unique_participants = hour_data['phone_number'].nunique()
                
                if unique_participants >= 2:
                    valid_meetings.append({
                        'loc_key': loc_key,
                        'hour': hour,
                        'participant_count': unique_participants,
                        'hour_data': hour_data
                    })
    
    if not valid_meetings:
        return None, None

    # Create map with tight focus on meeting points only
    valid_df = None
    if not df.empty:
        # Filter out invalid coordinates and ensure data quality
        valid_df = df[(df['LAT'] != 0) & (df['LON'] != 0) & 
                     (df['LAT'].notna()) & (df['LON'].notna()) &
                     (df['LAT'] >= 23.5) & (df['LAT'] <= 37.1) &  # Pakistan bounds
                     (df['LON'] >= 60.8) & (df['LON'] <= 75.1)]   # Pakistan bounds
        
        if not valid_df.empty:
            min_lat, max_lat = valid_df['LAT'].min(), valid_df['LAT'].max()
            min_lon, max_lon = valid_df['LON'].min(), valid_df['LON'].max()
            
            # Calculate center and zoom for tight focus
            center_lat = (min_lat + max_lat) / 2
            center_lon = (min_lon + max_lon) / 2
            
            # Calculate appropriate zoom level for tight focus
            lat_range = max_lat - min_lat
            lon_range = max_lon - min_lon
            max_range = max(lat_range, lon_range)
            
            # Use higher zoom levels for tighter focus
            if max_range > 5:
                zoom_start = 8
            elif max_range > 2:
                zoom_start = 10
            elif max_range > 1:
                zoom_start = 12
            elif max_range > 0.5:
                zoom_start = 14
            else:
                zoom_start = 16
        else:
            # Fallback if no valid coordinates
            center_lat, center_lon = 30.3753, 69.3451
            zoom_start = 6
    else:
        # Default Pakistan center and zoom (fallback)
        center_lat, center_lon = 30.3753, 69.3451
        zoom_start = 6

    # Create map with proper initial settings for tight focus
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=zoom_start,
        prefer_canvas=True
    )

    # Define colors for different participant counts - darker shades for better printing
    colors = {2: '#8B0000', 3: '#FF4500', 4: '#000080', 5: '#006400'}  # Dark red, dark orange, navy blue, dark green

    # Add markers for meeting locations
    meeting_data = []
    meeting_locations = []  # Store meeting locations for centering
    
    for meeting in valid_meetings:
        loc_key = meeting['loc_key']
        participant_count = meeting['participant_count']
        hour_data = meeting['hour_data']
        unique_phones = hour_data['phone_number'].unique()
        actual_participants = len(unique_phones)  # Number of different people

        # Only show meetings with 2+ participants (extra check)
        if actual_participants < 2:
            continue

        # Cap participant count for color scheme
        if actual_participants > 5:
            color_participants = 5
        else:
            color_participants = actual_participants

        # Get sample data for this location
        sample_data = hour_data.iloc[0]
        lat, lon = sample_data['LAT'], sample_data['LON']
        
        # Store location for centering
        meeting_locations.append([lat, lon])
        
        # Get file names (without .csv extension) and their times
        files_clean = unique_phones  # Use unique_phones directly

        # Calculate timeframe for this specific hour window
        # Ensure all times are within the same hour boundary
        sorted_times = hour_data['dt'].sort_values()
        hour_start = sorted_times.iloc[0].replace(minute=0, second=0, microsecond=0)
        hour_end = hour_start + timedelta(hours=1)
        hour_times = sorted_times[(sorted_times >= hour_start) & (sorted_times < hour_end)]
        if len(hour_times) == 0:
            continue  # Skip if no valid times in this hour
        start_time = hour_times.iloc[0]
        end_time = hour_times.iloc[-1]
        timeframe_str = f"{start_time.strftime('%H%M')} - {end_time.strftime('%H%M')}"
        date_str = start_time.strftime('%d %b %y')

        # Calculate individual entrance times for each unique participant within the window
        file_times = {}
        participant_names = {}  # Store names for each phone number
        for phone_number in unique_phones:
            file_data = hour_data[hour_data['phone_number'] == phone_number]
            times_for_file = []
            # Get the name for this phone number (take first occurrence)
            if not file_data.empty:
                participant_names[phone_number] = file_data.iloc[0].get('participant_name', phone_number)
            else:
                participant_names[phone_number] = phone_number
                
            for _, row in file_data.iterrows():
                if hour_start <= row['dt'] < hour_end:
                    time_diff = row['dt'] - start_time
                    minutes = int(time_diff.total_seconds() / 60)
                    if minutes <= min_time_hr * 60:
                        times_for_file.append(minutes)
            if times_for_file:
                file_times[phone_number] = times_for_file

        # Format the file times string (only for unique participants)
        files_with_times = []
        for phone_number in unique_phones:  # Use unique_phones directly
            times = file_times.get(phone_number, [])
            name = participant_names.get(phone_number, phone_number)
            # Format: "Name (Phone) (times)"
            if times:
                if len(times) == 1:
                    files_with_times.append(f"{name} ({phone_number}) ({times[0]} mins)")
                else:
                    times_str = ", ".join([f"{t} mins" for t in times])
                    files_with_times.append(f"{name} ({phone_number}) ({times_str})")
            else:
                # Include participants even if they don't have times within the window
                files_with_times.append(f"{name} ({phone_number}) (0 mins)")
        
        # Apply smart wrapping to the participant list
        files_str_wrapped = format_participant_list(files_with_times, max_chars_per_line=35)
        files_str = "; ".join(files_with_times)  # Keep original for summary table

        color = colors.get(color_participants, '#32CD32')
        radius = 6 + (color_participants - 2) * 2

        # Create detailed tooltip with smart text wrapping
        tooltip_html = f"""
        <div style="font-family: Arial, sans-serif; max-width: 500px; padding: 12px; font-size: 11px; background-color: white; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.15);">
            <div style="font-weight: bold; margin-bottom: 8px; color: #333; font-size: 12px; border-bottom: 1px solid #eee; padding-bottom: 4px;">
                {actual_participants} x participants
            </div>
            <div style="margin-bottom: 8px; color: #666; font-size: 11px;">
                Timeframe: {timeframe_str} ({date_str})
            </div>
            <div style="word-wrap: break-word; color: #666; max-width: 480px; line-height: 1.4; overflow-wrap: break-word; font-size: 10px;">
                {files_str_wrapped}
            </div>
        </div>
        """

        # Create simple text version for fallback
        tooltip_text = f"""{actual_participants} x participants\nTimeframe: {timeframe_str} ({date_str})\n{files_str}"""

        # Create marker with HTML tooltip for better wrapping
        marker = folium.CircleMarker(
            location=[lat, lon],
            radius=radius,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.8,
            tooltip=folium.Tooltip(tooltip_html, parse_html=True)
        )
        
        marker.add_to(m)

        # Store for summary table
        meeting_data.append({
            'Location': f"{lat:.6f}, {lon:.6f}",
            'Participants': actual_participants,  # Number of unique people
            'Files': files_str,
            'Timeframe': f"{timeframe_str} ({date_str})",
            'Total Visits': len(hour_data)  # Total number of visits (including multiple visits by same person)
        })

    # Center map on meeting points only
    if meeting_locations:
        # Calculate bounds based on meeting points only
        meeting_lats = [loc[0] for loc in meeting_locations]
        meeting_lons = [loc[1] for loc in meeting_locations]
        
        min_lat, max_lat = min(meeting_lats), max(meeting_lats)
        min_lon, max_lon = min(meeting_lons), max(meeting_lons)
        
        # No padding for maximum tight focus
        lat_padding = 0.0
        lon_padding = 0.0
        
        # Ensure minimum padding only for single points to prevent zoom issues
        if min_lat == max_lat:
            lat_padding = 0.0005
        if min_lon == max_lon:
            lon_padding = 0.0005
        
        bounds = [
            [min_lat - lat_padding, min_lon - lon_padding],
            [max_lat + lat_padding, max_lon + lon_padding]
        ]
        m.fit_bounds(bounds)

    # Generate intelligent insights instead of raw table
    if meeting_data:
        meeting_insights = generate_meeting_insights(meeting_data, df)  # Pass original dataframe
    else:
        meeting_insights = "No meetings found in the analyzed data."

    return m, meeting_insights

def analyze_meetings_at_locations(df, min_time_hr):
    """
    Analyze meetings at each location to find which files/individuals were present
    within the time window
    """
    meeting_analysis = {}

    # Group by location
    for loc_key in df['loc_key'].unique():
        location_data = df[df['loc_key'] == loc_key].copy()
        location_data = location_data.sort_values('dt')

        meetings = []
        file_presence = defaultdict(list)

        # Find all time pairs within the window
        for i in range(len(location_data)):
            for j in range(i + 1, len(location_data)):
                time_diff = location_data.iloc[j]['dt'] - location_data.iloc[i]['dt']
                time_diff_hours = time_diff.total_seconds() / 3600

                if time_diff_hours <= min_time_hr:
                    # This is a meeting
                    file1 = location_data.iloc[i]['file_id']
                    file2 = location_data.iloc[j]['file_id']

                    if file1 != file2:  # Different files
                        meeting = {
                            'time1': location_data.iloc[i]['dt'],
                            'time2': location_data.iloc[j]['dt'],
                            'file1': file1,
                            'file2': file2,
                            'time_gap': time_diff_hours,
                            'index1': location_data.index[i],
                            'index2': location_data.index[j]
                        }
                        meetings.append(meeting)

                        # Track file presence
                        file_presence[file1].append(location_data.iloc[i]['dt'])
                        file_presence[file2].append(location_data.iloc[j]['dt'])

        if meetings:
            # Aggregate meeting information
            all_files = set()
            all_times = []
            all_indices = set()

            for meeting in meetings:
                all_files.add(meeting['file1'])
                all_files.add(meeting['file2'])
                all_times.extend([meeting['time1'], meeting['time2']])
                all_indices.add(meeting['index1'])
                all_indices.add(meeting['index2'])

            meeting_analysis[loc_key] = {
                'files': sorted(list(all_files)),
                'times': sorted(list(set(all_times))),
                'indices': list(all_indices),
                'meeting_count': len(meetings),
                'participant_count': len(all_files),
                'time_gaps': [f"{m['time_gap']:.1f}h" for m in meetings]
            }

    return meeting_analysis

def create_enhanced_map(df, meeting_analysis, night_start, night_end, min_dist_km, number_points):
    """
    Create an enhanced map with meeting analysis
    """
    # Calculate center for map
    center_lat = df['LAT'].mean()
    center_lon = df['LON'].mean()

    # Create base map
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=12,
        prefer_canvas=True  # Better performance
    )

    # Color scheme for different meeting sizes - darker shades for better printing
    meeting_colors = {
        2: '#8B0000',  # Dark Red for 2 people
        3: '#FF4500',  # Dark Orange for 3 people
        4: '#000080',  # Navy Blue for 4 people
        5: '#006400',  # Dark Green for 5+ people
    }

    # Limit the number of markers to prevent performance issues
    max_markers = 100
    marker_count = 0

    for row_idx, row in df.iterrows():
        if marker_count >= max_markers:
            break

        meeting_info = row.get('meeting_info')
        if not meeting_info:
            continue

        participant_count = meeting_info['participant_count']
        color = meeting_colors.get(participant_count, '#32CD32')

        # Create simplified tooltip
        simple_tooltip = f"Meeting: {participant_count} participants\nFiles: {', '.join(meeting_info['files'][:2])}"

        # Create the main circle marker with size based on participant count
        circle_radius = 6 + (participant_count - 2) * 2  # 6 for 2 people, 8 for 3, 10 for 4, etc.

        folium.CircleMarker(
            location=(row['LAT'], row['LON']),
            radius=circle_radius,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.8,
            tooltip=simple_tooltip
        ).add_to(m)

        marker_count += 1

    return m

def create_detailed_tooltip(row, meeting_info):
    """
    Create a detailed tooltip showing meeting information
    """
    files_list = ", ".join(meeting_info['files'])
    times_list = ", ".join([t.strftime('%Y-%m-%d %H:%M') for t in meeting_info['times'][:5]])
    gaps_list = ", ".join(meeting_info['time_gaps'][:3])

    times_suffix = '...' if len(meeting_info['times']) > 5 else ''
    gaps_suffix = '...' if len(meeting_info['time_gaps']) > 3 else ''

    participant_count = meeting_info['participant_count']
    meeting_count = meeting_info['meeting_count']

    # Color coding for meeting size - darker shades for better printing
    size_color = {
        2: '#8B0000',  # Dark Red
        3: '#FF4500',  # Dark Orange
        4: '#000080',  # Navy Blue
        5: '#006400'   # Dark Green
    }.get(participant_count, '#006400')

    # Create a simpler, more reliable tooltip
    tooltip_html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 350px; padding: 10px;">
        <div style="background-color: {size_color}; color: white; padding: 8px; margin: -10px -10px 10px -10px; border-radius: 5px 5px 0 0;">
            <h4 style="margin: 0; text-align: center;">📍 Meeting Point</h4>
        </div>

        <div style="margin-bottom: 8px;">
            <strong>👥 Participants:</strong> {participant_count} people
        </div>

        <div style="margin-bottom: 8px;">
            <strong>📁 Files Present:</strong><br>
            <span style="font-size: 11px; color: #666;">{files_list}</span>
        </div>

        <div style="margin-bottom: 8px;">
            <strong>⏰ Meeting Times:</strong><br>
            <span style="font-size: 11px; color: #666;">{times_list}{times_suffix}</span>
        </div>

        <div style="margin-bottom: 8px;">
            <strong>⏱️ Time Gaps:</strong><br>
            <span style="font-size: 11px; color: #666;">{gaps_list}{gaps_suffix}</span>
        </div>

        <div style="margin-bottom: 8px;">
            <strong>🔍 Current Point:</strong><br>
            <span style="font-size: 11px; color: #666;">{row.get('file_id','')} at {row['Time']}</span>
        </div>

        <div style="margin-bottom: 8px;">
            <strong>📊 Meeting Count:</strong> {meeting_count} interactions
        </div>

        <div style="font-size: 10px; color: #999; margin-top: 10px; padding-top: 8px; border-top: 1px solid #eee;">
            Location: {row['LAT']:.6f}, {row['LON']:.6f}
        </div>
    </div>
    """

    return tooltip_html

def create_simple_tooltip(row, meeting_info):
    """
    Create a simple tooltip for hover
    """
    participant_count = meeting_info['participant_count']
    files_list = ", ".join(meeting_info['files'][:3])

    return f"Meeting: {participant_count} participants\nFiles: {files_list}"

def generate_meeting_insights(meeting_data, df):
    """
    Generate intelligent insights from meeting data instead of raw table
    """
    if not meeting_data:
        return "No meetings found in the analyzed data."
    
    insights = []
    
    # Create location mapping from coordinates to location names
    location_mapping = {}
    if 'LAT' in df.columns and 'LON' in df.columns and 'Location' in df.columns:
        for _, row in df.iterrows():
            if pd.notna(row['LAT']) and pd.notna(row['LON']) and pd.notna(row['Location']):
                coord_key = f"{row['LAT']:.6f}, {row['LON']:.6f}"
                location_mapping[coord_key] = row['Location']
    
    # Extract all participants and their meeting patterns
    participant_meetings = {}
    location_meetings = {}
    meeting_pairs = {}  # Track who met whom
    
    for meeting in meeting_data:
        location = meeting['Location']
        participants = meeting['Files']
        timeframe = meeting['Timeframe']
        
        # Parse participants from the files string
        participant_list = []
        for part in participants.split(';'):
            part = part.strip()
            if '(' in part and ')' in part:
                # Extract name and phone number
                name_start = part.find('(')
                name_end = part.find(')')
                if name_start != -1 and name_end != -1:
                    phone = part[name_start+1:name_end]
                    name = part[:name_start].strip()
                    participant_list.append((name, phone))
        
        # Track participant meeting patterns
        for name, phone in participant_list:
            if phone not in participant_meetings:
                participant_meetings[phone] = {'name': name, 'meetings': [], 'locations': set()}
            participant_meetings[phone]['meetings'].append({
                'location': location,
                'timeframe': timeframe,
                'participants': len(participant_list)
            })
            participant_meetings[phone]['locations'].add(location)
        
        # Track meeting pairs (who met whom)
        for i, (name1, phone1) in enumerate(participant_list):
            for j, (name2, phone2) in enumerate(participant_list):
                if i < j:  # Avoid duplicates
                    pair_key = tuple(sorted([phone1, phone2]))
                    if pair_key not in meeting_pairs:
                        meeting_pairs[pair_key] = {
                            'person1': (name1, phone1),
                            'person2': (name2, phone2),
                            'meetings': []
                        }
                    meeting_pairs[pair_key]['meetings'].append({
                        'location': location,
                        'timeframe': timeframe
                    })
        
        # Track location patterns
        if location not in location_meetings:
            location_meetings[location] = []
        location_meetings[location].append({
            'participants': participant_list,
            'timeframe': timeframe,
            'count': meeting['Participants']
        })
    
    # Generate insights
    
    # 1. Most frequent meeting pairs (who met whom)
    frequent_pairs = []
    for pair_key, pair_data in meeting_pairs.items():
        if len(pair_data['meetings']) > 1:
            frequent_pairs.append({
                'person1': pair_data['person1'],
                'person2': pair_data['person2'],
                'meeting_count': len(pair_data['meetings']),
                'locations': len(set(m['location'] for m in pair_data['meetings']))
            })
    
    frequent_pairs.sort(key=lambda x: x['meeting_count'], reverse=True)
    
    if frequent_pairs:
        insights.append("\n🔍 **Frequent Meeting Pairs:**")
        for pair in frequent_pairs[:3]:
            person1_name, person1_phone = pair['person1']
            person2_name, person2_phone = pair['person2']
            insights.append(f"• {person1_name} ({person1_phone}) and {person2_name} ({person2_phone}) met {pair['meeting_count']} times at {pair['locations']} different locations")
    
    # 2. Travel patterns (same participants at different locations in short time)
    travel_patterns = []
    for pair_key, pair_data in meeting_pairs.items():
        if len(pair_data['meetings']) > 1:
            # Check if meetings at different locations are close in time
            meetings = sorted(pair_data['meetings'], key=lambda x: x['timeframe'])
            for i in range(len(meetings) - 1):
                current = meetings[i]
                next_meeting = meetings[i + 1]
                
                # Parse timeframes to check if they're close
                try:
                    current_timeframe = current['timeframe']
                    next_timeframe = next_meeting['timeframe']
                    
                    # Extract time and date from timeframe format like "1745 - 1842 (5 Jul 25)"
                    current_time_parts = current_timeframe.split(' - ')
                    next_time_parts = next_timeframe.split(' - ')
                    
                    if len(current_time_parts) >= 2 and len(next_time_parts) >= 2:
                        current_start = current_time_parts[0]
                        current_end = current_time_parts[1].split(' (')[0]  # Remove date part
                        next_start = next_time_parts[0]
                        next_end = next_time_parts[1].split(' (')[0]  # Remove date part
                        
                        # Extract date from timeframe
                        date_match = None
                        if '(' in current_timeframe and ')' in current_timeframe:
                            date_part = current_timeframe.split('(')[1].split(')')[0]
                            date_match = date_part
                        
                        # Simple time comparison (you might want to improve this)
                        if current['location'] != next_meeting['location']:
                            person1_name, person1_phone = pair_data['person1']
                            person2_name, person2_phone = pair_data['person2']
                            
                            # Get location names
                            from_location = location_mapping.get(current['location'], current['location'])
                            to_location = location_mapping.get(next_meeting['location'], next_meeting['location'])
                            
                            # Format timeframe properly
                            timeframe_str = f"({current_start} - {next_end})"
                            if date_match:
                                timeframe_str += f", {date_match}"
                            
                            travel_patterns.append({
                                'person1': (person1_name, person1_phone),
                                'person2': (person2_name, person2_phone),
                                'from': from_location,
                                'to': to_location,
                                'timeframe': timeframe_str
                            })
                except:
                    continue
    
    if travel_patterns:
        insights.append("\n🚗 **Potential Travel Patterns:**")
        for pattern in travel_patterns[:3]:
            person1_name, person1_phone = pattern['person1']
            person2_name, person2_phone = pattern['person2']
            insights.append(f"• {person1_name} and {person2_name} moved from {pattern['from']} to {pattern['to']} {pattern['timeframe']}")
    
    # 3. Popular meeting locations with location names
    popular_locations = []
    for location, meetings in location_meetings.items():
        if len(meetings) > 1:
            unique_participants = set()
            for meeting in meetings:
                for name, phone in meeting['participants']:
                    unique_participants.add(phone)
            
            popular_locations.append({
                'location': location,
                'meeting_count': len(meetings),
                'unique_participants': len(unique_participants)
            })
    
    popular_locations.sort(key=lambda x: x['meeting_count'], reverse=True)
    
    if popular_locations:
        insights.append("\n📍 **Popular Meeting Locations:**")
        for location in popular_locations[:3]:
            # Get location name from mapping
            location_name = location_mapping.get(location['location'], location['location'])
            insights.append(f"• {location_name}: {location['meeting_count']} meetings with {location['unique_participants']} different people")
    
    # 4. Meeting size patterns
    meeting_sizes = {}
    for meeting in meeting_data:
        size = meeting['Participants']
        meeting_sizes[size] = meeting_sizes.get(size, 0) + 1
    
    if meeting_sizes:
        insights.append("\n👥 **Meeting Size Analysis:**")
        for size, count in sorted(meeting_sizes.items()):
            insights.append(f"• {count} meetings with {size} participants")
    
    # 5. Time-based patterns
    time_patterns = {}
    for meeting in meeting_data:
        timeframe = meeting['Timeframe']
        try:
            time_part = timeframe.split(' - ')[0]
            hour = int(time_part[:2]) if len(time_part) >= 2 else 0
            if hour < 6:
                period = "Late Night"
            elif hour < 12:
                period = "Morning"
            elif hour < 18:
                period = "Afternoon"
            else:
                period = "Evening"
            
            time_patterns[period] = time_patterns.get(period, 0) + 1
        except:
            continue
    
    if time_patterns:
        insights.append("\n⏰ **Time Pattern Analysis:**")
        for period, count in sorted(time_patterns.items(), key=lambda x: x[1], reverse=True):
            insights.append(f"• {count} meetings during {period}")
    
    # 6. Overall summary
    total_meetings = len(meeting_data)
    total_participants = len(participant_meetings)
    total_locations = len(location_meetings)
    
    insights.append(f"\n📊 **Overall Summary:**")
    insights.append(f"• Total meetings analyzed: {total_meetings}")
    insights.append(f"• Unique participants: {total_participants}")
    insights.append(f"• Different locations: {total_locations}")
    
    if total_meetings > 0:
        avg_participants = sum(m['Participants'] for m in meeting_data) / total_meetings
        insights.append(f"• Average participants per meeting: {avg_participants:.1f}")
    
    return "\n\n".join(insights)

# Keep the original build_link_graph_geo function unchanged
def build_link_graph_geo(
    df,
    top_n=20,
    highlight_nodes=None,
    mode="single",
    file_counts=None,
    file_ids=None,
    bname_map=None,
    file_titles=None,
    show_community_rectangles=True
):
    """
    Original graph building function - unchanged to preserve functionality
    """
    # This would contain the original graph building logic
    # For now, we'll import it from the original geo module
    import geo
    return geo.build_link_graph_geo(
        df, top_n, highlight_nodes, mode, file_counts,
        file_ids, bname_map, file_titles, show_community_rectangles
    ) 