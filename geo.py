# geo.py
import pandas as pd
import folium
from collections import Counter
import networkx as nx
import plotly.graph_objects as go
from folium.features import DivIcon
from geopy.distance import geodesic
import math
import logging
import numpy as np
from collections import defaultdict
from sklearn.cluster import SpectralClustering
import plotly.express as px
import streamlit as st

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def parse_time_column(time_val):
    """
    Parse a timestamp string into a pandas.Timestamp, returning NaT on failure.
    """
    try:
        return pd.to_datetime(time_val)
    except Exception:
        return pd.NaT

def add_callouts_to_map(
    m,
    df,
    indices_to_label,
    min_dist_km=5,
    max_callouts=10
):
    import math
    from folium.features import DivIcon
    from geopy.distance import geodesic

    # Check if required columns exist
    if 'LAT' not in df.columns or 'LON' not in df.columns:
        logger.warning("LAT or LON columns not found in add_callouts_to_map, skipping callouts")
        return

    df = df.sort_values('dt').reset_index(drop=True)
    if not indices_to_label:
        return

    # compute jump distances between successive labels
    jumps = []
    last_idx = indices_to_label[0]
    for idx in indices_to_label[1:]:
        d_km = geodesic(
            (df.at[last_idx, 'LAT'], df.at[last_idx, 'LON']),
            (df.at[idx, 'LAT'], df.at[idx, 'LON'])
        ).km
        jumps.append({'idx': idx, 'dist': d_km})
        last_idx = idx

    first_idx = indices_to_label[0]
    last_idx = indices_to_label[-1]

    jumps.sort(key=lambda x: x['dist'], reverse=True)
    chosen_jumps_indices = [j['idx'] for j in jumps[:max_callouts-2]]

    final_indices = []
    seen_indices = set()
    if first_idx not in seen_indices:
        final_indices.append(first_idx)
        seen_indices.add(first_idx)
    for idx in chosen_jumps_indices:
        if idx not in seen_indices:
            final_indices.append(idx)
            seen_indices.add(idx)
    if last_idx not in seen_indices:
        final_indices.append(last_idx)
        seen_indices.add(last_idx)

    final_indices.sort(key=lambda x: df.loc[x, 'dt'])

    n = len(final_indices)
    if n == 0:
        return

    radius = 0.02  # degrees
    for k, idx in enumerate(final_indices):
        row = df.loc[idx]
        # Double-check columns exist before accessing
        if 'LAT' not in row.index or 'LON' not in row.index:
            logger.warning(f"LAT or LON not found in row {idx}, skipping callout")
            continue
        lat0, lon0 = row['LAT'], row['LON']
        t = row['dt']
        if pd.isna(t):
            continue
        txt = t.strftime("%H%M, %d %b %y")
        angle = 2 * math.pi * k / n
        off_lat = lat0 + radius * math.cos(angle)
        off_lon = lon0 + radius * math.sin(angle)

        folium.PolyLine(
            locations=[(lat0, lon0), (off_lat, off_lon)],
            color="black", weight=1, opacity=0.7
        ).add_to(m)

        folium.map.Marker(
            (off_lat, off_lon),
            icon=DivIcon(
                icon_size=(150, 40),
                icon_anchor=(0, 0),
                html=f'''
                <div style="
                    background:rgba(255,255,255,0.9);
                    border:1px solid #333;
                    border-radius:4px;
                    padding:4px 6px;
                    font-size:12px;
                    font-family:Arial;
                    color:#191970;
                    box-shadow:2px 2px 5px rgba(0,0,0,0.3);
                    white-space: nowrap;">{txt}</div>
                '''
            )
        ).add_to(m)




def detect_probable_home(df, night_start=18, night_end=6):
    """Detect probable home location based on most frequent night activity"""
    if df.empty:
        return None
    
    # Create night mask
    def is_night(hours):
        if night_start < night_end:
            return (night_start <= hours) & (hours < night_end)
        return (hours >= night_start) | (hours < night_end)
    
    df['is_night'] = is_night(df['dt'].dt.hour)
    night_df = df[df['is_night']]
    
    if night_df.empty:
        return None
    
    # Group by location (rounded coordinates)
    night_df = night_df.copy()  # Create a copy to avoid SettingWithCopyWarning
    night_df['loc_key'] = night_df['LAT'].round(6).astype(str) + "," + night_df['LON'].round(6).astype(str)
    location_counts = night_df['loc_key'].value_counts()
    
    if location_counts.empty:
        return None
    
    # Get most frequent night location
    most_frequent_loc = location_counts.index[0]
    lat, lon = map(float, most_frequent_loc.split(','))
    
    return {'lat': lat, 'lon': lon, 'count': location_counts.iloc[0]}

def create_distance_clusters(df, cluster_radius_km=5):
    """Create clusters based on geographic distance"""
    from sklearn.cluster import DBSCAN
    import numpy as np
    
    if df.empty:
        return []
    
    # Prepare coordinates for clustering
    coords = df[['LAT', 'LON']].values
    
    # Convert km to degrees (approximate)
    # 1 degree ≈ 111 km
    eps_degrees = cluster_radius_km / 111.0
    
    # Perform DBSCAN clustering
    clustering = DBSCAN(eps=eps_degrees, min_samples=2).fit(coords)
    
    # Get cluster labels
    cluster_labels = clustering.labels_
    
    # Create cluster information
    clusters = []
    for cluster_id in set(cluster_labels):
        if cluster_id == -1:  # Skip noise points
            continue
            
        cluster_mask = cluster_labels == cluster_id
        cluster_df = df[cluster_mask]
        
        if len(cluster_df) < 2:
            continue
        
        # Calculate cluster center
        center_lat = cluster_df['LAT'].mean()
        center_lon = cluster_df['LON'].mean()
        
        # Get date range
        min_date = cluster_df['dt'].min()
        max_date = cluster_df['dt'].max()
        date_range = f"{min_date.strftime('%d %b')} - {max_date.strftime('%d %b')}"
        
        # Get activity count
        activity_count = len(cluster_df)
        
        clusters.append({
            'center_lat': center_lat,
            'center_lon': center_lon,
            'date_range': date_range,
            'activity_count': activity_count,
            'points': cluster_df
        })
    
    return clusters

@st.cache_data(ttl=1800)  # Cache for 30 minutes
def plot_map(
    df,
    night_start=18,
    night_end=6,
    min_dist_km=5,
    min_time_hr=6,
    number_points=True,
    mode="single",
    common_locations=None
):
    """
    Optimized map plotting with vectorized operations and better performance
    """
    import folium
    from folium.features import DivIcon
    import numpy as np
    import math
    from collections import Counter
    import logging

    logger = logging.getLogger(__name__)
    
    # Early validation
    required_cols = ['LAT', 'LON', 'Time']
    if not all(col in df.columns for col in required_cols):
        logger.warning("Missing required columns")
        return None

    # Vectorized numeric conversion
    df = df.copy()
    df['LAT'] = pd.to_numeric(df['LAT'], errors='coerce')
    df['LON'] = pd.to_numeric(df['LON'], errors='coerce')
    
    # Vectorized filtering
    valid_coords = df['LAT'].notna() & df['LON'].notna()
    df = df[valid_coords]
    
    if df.empty:
        logger.warning("No valid coordinates found")
        return None
    
    # Vectorized geographic bounds filtering
    in_bounds = (
        df['LAT'].between(23.0, 38.0) & 
        df['LON'].between(60.0, 78.0)
    )
    df = df[in_bounds]
    
    if df.empty:
        logger.warning("No data within geographic bounds")
        return None
    
    # Optimized datetime parsing
    df['dt'] = pd.to_datetime(df['Time'], errors='coerce')
    df = df[df['dt'].notna()]
    
    if df.empty:
        logger.warning("No valid datetime data")
        return None

    # Multi-mode optimization
    if mode == "multi" and common_locations:
        # Vectorized location key creation
        df["loc_key"] = df['LAT'].round(6).astype(str) + "," + df['LON'].round(6).astype(str)
        
        if min_time_hr > 0:
            # Filter to common locations only when time window > 0
            df = df[df['loc_key'].isin(common_locations)]
        
        if min_time_hr >= 0 and not df.empty:
            # Optimized time-based filtering with vectorized operations
            df = df.sort_values('dt').reset_index(drop=True)
            
            # Use numpy for faster operations
            times = df['dt'].values
            file_ids = df['file_id'].values
            loc_keys = df['loc_key'].values
            
            keep_indices = set()
            
            # Vectorized group processing
            for loc_key in df['loc_key'].unique():
                mask = loc_keys == loc_key
                group_times = times[mask]
                group_files = file_ids[mask]
                group_indices = np.where(mask)[0]
                
                if len(np.unique(group_files)) > 1:
                    # Vectorized time difference calculation
                    for i in range(len(group_times)):
                        for j in range(i + 1, len(group_times)):
                            if group_files[i] != group_files[j]:
                                time_diff = group_times[j] - group_times[i]
                                time_diff_hours = pd.Timedelta(time_diff).total_seconds() / 3600
                                
                                if min_time_hr == 0 or time_diff_hours <= min_time_hr:
                                    keep_indices.add(group_indices[i])
                                    keep_indices.add(group_indices[j])
            
            df = df.loc[list(keep_indices)].reset_index(drop=True)
        
        df.drop(columns=["loc_key"], inplace=True)

    # Vectorized night detection
    def is_night_vectorized(hours):
        if night_start < night_end:
            return (night_start <= hours) & (hours < night_end)
        return (hours >= night_start) | (hours < night_end)
    
    df['is_night'] = is_night_vectorized(df['dt'].dt.hour)
    df = df.sort_values('dt').reset_index(drop=True)

    # Optimized map bounds calculation
    lat_min, lat_max = df['LAT'].min(), df['LAT'].max()
    lon_min, lon_max = df['LON'].min(), df['LON'].max()
    
    if pd.isna(lat_min) or pd.isna(lat_max) or pd.isna(lon_min) or pd.isna(lon_max):
        center = [33.7294, 73.0931]  # Islamabad fallback
        bounds = [[33.5, 72.8], [34.0, 73.4]]
        zoom = 10
    else:
        # Calculate center point
        center = [(lat_min + lat_max) / 2, (lon_min + lon_max) / 2]
        
        # Calculate range and ensure minimum bounds
        lat_range = lat_max - lat_min
        lon_range = lon_max - lon_min
        
        # Ensure minimum bounds to prevent zoom issues
        min_range = 0.01  # Minimum 0.01 degrees (~1.1 km)
        if lat_range < min_range:
            lat_padding = (min_range - lat_range) / 2
            lat_min -= lat_padding
            lat_max += lat_padding
        
        if lon_range < min_range:
            lon_padding = (min_range - lon_range) / 2
            lon_min -= lon_padding
            lon_max += lon_padding
        
        # Set bounds with padding
        bounds = [[lat_min, lon_min], [lat_max, lon_max]]
        
        # Calculate appropriate zoom level
        max_range = max(lat_range, lon_range)
        if max_range < 0.01:
            zoom = 15  # Very close zoom for small areas
        elif max_range < 0.1:
            zoom = 12  # City level
        elif max_range < 0.5:
            zoom = 10  # Regional level
        elif max_range < 2:
            zoom = 8   # State level
        else:
            zoom = 6   # Country level

    m = folium.Map(location=center, zoom_start=zoom)
    
    # Force fit bounds with a small delay to ensure proper centering
    m.fit_bounds(bounds, padding=[0.1, 0.1])

    # Optimized distance/time filtering
    MIN_DIST = min_dist_km * 1000
    MIN_TIME = min_time_hr * 60
    
    if min_time_hr == 0:
        indices_to_label = list(range(len(df)))
    elif min_dist_km == 0 and min_time_hr == 0:
        indices_to_label = list(range(len(df)))
    else:
        # Vectorized distance calculation
        lats = df['LAT'].values
        lons = df['LON'].values
        times = df['dt'].values
        
        indices_to_label = [0]  # Always include first point
        last_idx = 0
        
        # Vectorized distance calculation using numpy
        for i in range(1, len(df)):
            lat1, lon1 = lats[last_idx], lons[last_idx]
            lat2, lon2 = lats[i], lons[i]
            
            # Optimized haversine calculation
            d_lat = np.radians(lat2 - lat1)
            d_lon = np.radians(lon2 - lon1)
            a = (np.sin(d_lat/2)**2 + 
                 np.cos(np.radians(lat1)) * np.cos(np.radians(lat2)) * np.sin(d_lon/2)**2)
            c = 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
            d = 6371000 * c  # Earth radius in meters
            
            # Optimized time calculation
            time_diff = times[i] - times[last_idx]
            t = pd.Timedelta(time_diff).total_seconds() / 60
            
            if (min_dist_km == 0 or d > MIN_DIST) and (min_time_hr == 0 or t > MIN_TIME):
                indices_to_label.append(i)
                last_idx = i
        
        # Always include last point
        if len(df) > 1 and (len(df) - 1) not in indices_to_label:
            indices_to_label.append(len(df) - 1)

    # Optimized marker creation
    indices_to_label_set = set(indices_to_label)
    
    # Pre-calculate colors and templates
    night_color = '#000000'
    day_color = '#FFA500'
    
    night_html_template = '''
        <div style="font-size: 14px; font-weight: bold; color: yellow; 
             -webkit-text-stroke: 1px black; text-shadow: 1px 1px 2px black;">{}</div>
    '''
    
    day_html_template = '''
        <div style="font-size: 14px; font-weight: bold; color: black; 
             text-shadow: 1px 1px 2px white;">{}</div>
    '''
    
    # Vectorized sequential numbering
    filtered_indices_to_label = []
    for idx in indices_to_label:
        if idx in df.index:
            filtered_position = df.index.get_loc(idx)
            filtered_indices_to_label.append(filtered_position)
    
    filtered_indices_set = set(filtered_indices_to_label)
    
    # Batch marker creation
    for position, (i, row) in enumerate(df.iterrows()):
        is_night = row['is_night']
        color = night_color if is_night else day_color
        
        popup_html = f"File: {row.get('file_id','')}<br>Time: {row['Time']}<br>Type: {row.get('Type','')}"
        
        folium.CircleMarker(
            location=(row['LAT'], row['LON']),
            radius=6,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.85,
            popup=popup_html
        ).add_to(m)

        if number_points and position in filtered_indices_set:
            html_template = night_html_template if is_night else day_html_template
            html = html_template.format(position + 1)
            
            folium.map.Marker(
                (row['LAT'], row['LON']),
                icon=DivIcon(icon_size=(30, 30), icon_anchor=(15, 15), html=html)
            ).add_to(m)

    # Optimized callouts
    try:
        from geo import add_callouts_to_map
        if filtered_indices_to_label:
            add_callouts_to_map(m, df, filtered_indices_to_label, min_dist_km=min_dist_km, max_callouts=10)
    except Exception as e:
        logger.warning(f"Callouts skipped due to error: {e}")

    # Add probable home marker for single mode
    if mode == "single":
        home_location = detect_probable_home(df, night_start, night_end)
        if home_location:
            folium.Marker(
                location=(home_location['lat'], home_location['lon']),
                icon=folium.Icon(color='red', icon='star', prefix='fa'),
                popup=f"Probable Home<br>Night Activities: {home_location['count']}"
            ).add_to(m)

    # Add legend to the map
    legend_html = '''
    <div style="position: fixed; 
                bottom: 10px; left: 10px; width: 350px; height: 40px; 
                background-color: white; border:2px solid grey; z-index:9999; 
                font-size:12px; padding: 8px; border-radius: 5px;">
    <span style="color: black; font-weight: bold;">Legend: </span>
    <span style="color: black;"><i class="fa fa-circle" style="color:black"></i> Night Activities</span>
    <span style="color: black;"> | </span>
    <span style="color: black;"><i class="fa fa-circle" style="color:orange"></i> Day Activities</span>
    <span style="color: black;"> | </span>
    <span style="color: black;"><i class="fa fa-star" style="color:red"></i> Probable Home</span>
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))

    return m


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
    Optimized social graph building with vectorized operations and better performance
    """
    import numpy as np
    from community import best_partition
    import logging

    logger = logging.getLogger(__name__)
    
    if df.empty:
        return None

    # Helper functions for centrality calculations
    def calculate_centrality_metrics(G):
        """Calculate various centrality metrics for nodes with optimized performance"""
        metrics = {}
        
        # Degree centrality
        metrics['degree_centrality'] = nx.degree_centrality(G)
        
        # Betweenness centrality (identifies bridge nodes)
        try:
            metrics['betweenness_centrality'] = nx.betweenness_centrality(G, k=min(100, len(G.nodes())))
        except:
            metrics['betweenness_centrality'] = {node: 0 for node in G.nodes()}
        
        # Closeness centrality
        try:
            metrics['closeness_centrality'] = nx.closeness_centrality(G)
        except:
            metrics['closeness_centrality'] = {node: 0 for node in G.nodes()}
        
        # Eigenvector centrality (influence measure)
        try:
            metrics['eigenvector_centrality'] = nx.eigenvector_centrality_numpy(G, max_iter=1000)
        except:
            metrics['eigenvector_centrality'] = {node: 0 for node in G.nodes()}
        
        # PageRank
        try:
            metrics['pagerank'] = nx.pagerank(G, alpha=0.85)
        except:
            metrics['pagerank'] = {node: 0 for node in G.nodes()}
        
        return metrics

    def detect_communities(G):
        """Detect communities using multiple algorithms with optimized performance"""
        communities = {}
        
        # Louvain method
        try:
            partition = best_partition(G)
            communities['louvain'] = partition
        except:
            communities['louvain'] = {node: 0 for node in G.nodes()}
        
        # Label propagation
        try:
            communities['label_propagation'] = nx.community.label_propagation_communities(G)
        except:
            communities['label_propagation'] = [set(G.nodes())]
        
        return communities

    def identify_bridge_nodes(G, communities):
        """Identify nodes that connect different communities"""
        bridge_nodes = set()
        
        if 'louvain' in communities:
            partition = communities['louvain']
            for node in G.nodes():
                node_community = partition.get(node, 0)
                neighbor_communities = set()
                for neighbor in G.neighbors(node):
                    neighbor_community = partition.get(neighbor, 0)
                    if neighbor_community != node_community:
                        neighbor_communities.add(neighbor_community)
                if len(neighbor_communities) > 1:
                    bridge_nodes.add(node)
        
        return bridge_nodes

    def create_community_shapes(G, pos, communities):
        """Create dashed rectangles or circles around communities with different colors"""
        shapes = []
        
        if 'louvain' in communities and len(communities['louvain']) > 0:
            partition = communities['louvain']
            community_groups = {}
            
            # Group nodes by community
            for node in G.nodes():
                community_id = partition.get(node, 0)
                if community_id not in community_groups:
                    community_groups[community_id] = []
                community_groups[community_id].append(node)
            
            # Define different colors for each community - darker shades for better printing
            community_colors = [
                '#8B0000',  # Dark Red
                '#006400',  # Dark Green
                '#000080',  # Navy Blue
                '#8B4513',  # Saddle Brown
                '#FF4500',  # Dark Orange
                '#4B0082',  # Indigo
                '#2F4F4F',  # Dark Slate Gray
                '#8B008B',  # Dark Magenta
                '#556B2F',  # Dark Olive Green
                '#B8860B',  # Dark Goldenrod
                '#DC143C',  # Crimson
                '#006400',  # Dark Green
                '#8B0000',  # Dark Red
                '#4B0082',  # Indigo
                '#2F4F4F',  # Dark Slate Gray
                '#8B4513',  # Saddle Brown
                '#8B008B',  # Dark Magenta
                '#556B2F',  # Dark Olive Green
                '#B8860B',  # Dark Goldenrod
                '#DC143C'   # Crimson
            ]
            
            # Create shapes for each community with more than 1 node
            for community_id, nodes in community_groups.items():
                if len(nodes) > 1:
                    # Calculate bounding box for the community
                    x_coords = [pos[node][0] for node in nodes]
                    y_coords = [pos[node][1] for node in nodes]
                    
                    x_min, x_max = min(x_coords), max(x_coords)
                    y_min, y_max = min(y_coords), max(y_coords)
                    
                    # Add padding around the community
                    padding = 0.1
                    x_min -= padding
                    x_max += padding
                    y_min -= padding
                    y_max += padding
                    
                    # Use different color for each community with better distribution
                    # Use community_id to ensure consistent colors for same communities
                    color_index = (community_id * 7) % len(community_colors)  # Better distribution
                    community_color = community_colors[color_index]
                    
                    # Create dashed rectangle
                    shape = {
                        'type': 'rect',
                        'x0': x_min,
                        'x1': x_max,
                        'y0': y_min,
                        'y1': y_max,
                        'line': {
                            'color': community_color,
                            'width': 2,
                            'dash': 'dash'
                        },
                        'fillcolor': 'rgba(255,255,255,0.1)',
                        'fillrule': 'evenodd',
                        'layer': 'below'
                    }
                    shapes.append(shape)
        
        return shapes

    def smart_label(name, number, conns, centrality_info=None, community_info=None, file_info=None, node_color=None):
        """Optimized label generation for both single and multi mode with black text color"""
        # Always use black for text color
        text_color = '#000000'
        
        if mode == "multi":
            if name != number:
                label = f'<span style="color: {text_color}"><b>{name}</b><br><b>{number}</b><br>Connections: {conns}'
            else:
                label = f'<span style="color: {text_color}"><b>{number}</b><br>Connections: {conns}'
            
            if centrality_info:
                label += f"<br>Influence: {centrality_info:.3f}"
            
            if file_info:
                label += f"<br>Cross-File: {file_info}"
            
            if community_info:
                label += f"<br>Group: {community_info}"
            
            label += '</span>'
        else:
            if name != number:
                label = f'<span style="color: {text_color}">{name}<br><b>({number})</b><br>Conns: {conns}</span>'
            else:
                label = f'<span style="color: {text_color}"><b>{number}</b><br>Conns: {conns}</span>'
        
        return label

    # Optimized data validation
    def valid_num(n):
        s = str(n)
        # Check if it's a digit and has reasonable length
        if not s.isdigit() or len(s) < 7 or len(s) > 15:
            return False
        
        # Check for repeated patterns (likely concatenated numbers)
        if len(s) > 12:
            # Check for repeated sequences
            for i in range(3, len(s)//2 + 1):
                if len(s) % i == 0:
                    pattern = s[:i]
                    if s == pattern * (len(s) // i):
                        return False
        
        # Check for suspicious patterns
        if len(set(s)) <= 2 and len(s) > 8:
            return False
        
        # Check for numbers that start with 0 and are too long
        if s.startswith('0') and len(s) > 12:
            return False
            
        # Check for numbers that look like concatenated phone numbers
        if len(s) > 12:
            # Look for common phone number patterns that might be concatenated
            if any(s.count(digit) > len(s) * 0.3 for digit in set(s)):
                return False
        
        return True

    def is_garbage_number(n):
        s = str(n)
        # Enhanced garbage detection
        if len(set(s)) <= 2 and len(s) > 8:
            return True
        if len(s) < 7 or len(s) > 15:
            return True
        if s.startswith('0') and len(s) > 12:
            return True
        
        # Check for concatenated numbers (like 5554241494444153)
        if len(s) > 12:
            # Check for repeated patterns
            for i in range(3, len(s)//2 + 1):
                if len(s) % i == 0:
                    pattern = s[:i]
                    if s == pattern * (len(s) // i):
                        return True
            
            # Check for suspicious digit distributions
            digit_counts = {}
            for digit in s:
                digit_counts[digit] = digit_counts.get(digit, 0) + 1
            
            # If any digit appears more than 30% of the time in a long number
            if any(count > len(s) * 0.3 for count in digit_counts.values()):
                return True
        
        return False

    # Vectorized data filtering
    valid_mask = (
        df['ANumber'].apply(valid_num) & 
        df['BNumber'].apply(valid_num) &
        ~df['ANumber'].apply(is_garbage_number) & 
        ~df['BNumber'].apply(is_garbage_number)
    )
    df = df[valid_mask]
    
    if df.empty:
        return None

    # Optimized graph construction
    G = nx.Graph()
    
    # Vectorized edge addition
    edges = df[['ANumber', 'BNumber']].values
    G.add_edges_from(edges)
    
    # Multi-mode optimization with enhanced Key Actor detection
    if mode == "multi" and file_counts:
        # Filter to multi-file numbers only (appears in 2+ files)
        multi_file_numbers = {num for num, count in file_counts.items() if count >= 2}
        
        # Create a new graph with only multi-file numbers that have connections
        G_multi = nx.Graph()
        
        # Add edges between multi-file numbers
        for edge in G.edges():
            u, v = edge
            if u in multi_file_numbers and v in multi_file_numbers:
                G_multi.add_edge(u, v)
        
        # Only add nodes that have at least one connection
        connected_nodes = set()
        for edge in G_multi.edges():
            connected_nodes.add(edge[0])
            connected_nodes.add(edge[1])
        
        # Create final graph with only connected nodes
        G_final = nx.Graph()
        for edge in G_multi.edges():
            G_final.add_edge(edge[0], edge[1])
        
        G = G_final
        
        # Enhanced Key Actor identification
        if len(G.nodes()) > 0:
            # Calculate influence metrics for multi-file numbers
            influence_scores = {}
            for node in G.nodes():
                # File presence score (higher = more files)
                file_score = file_counts.get(str(node), 0)
                
                # Degree centrality (connections)
                degree_score = G.degree(node)
                
                # Combined influence score
                influence_scores[node] = file_score * 0.7 + degree_score * 0.3
            
            # Sort by influence score
            sorted_key_actors = sorted(influence_scores.items(), key=lambda x: x[1], reverse=True)
            
            # Keep top Key Actors if graph is too large
            if len(G.nodes()) > top_n:
                top_key_actors = [node for node, score in sorted_key_actors[:top_n]]
                G_top = nx.Graph()
                for edge in G.edges():
                    u, v = edge
                    if u in top_key_actors and v in top_key_actors:
                        G_top.add_edge(u, v)
                G = G_top

    if not G.nodes:
        return None

    # Optimized degree calculation
    degs = dict(G.degree())
    
    # Top node selection
    if mode == "multi":
        if len(G.nodes()) > top_n:
            tops = sorted(degs, key=degs.get, reverse=True)[:top_n]
            # Create a new graph with top nodes to avoid frozen graph issues
            G_top = nx.Graph()
            for edge in G.edges():
                u, v = edge
                if u in tops and v in tops:
                    G_top.add_edge(u, v)
            G = G_top
            degs = dict(G.degree())
    else:
        if not highlight_nodes:
            tops = sorted(degs, key=degs.get, reverse=True)[:top_n]
            # Create a new graph with top nodes to avoid frozen graph issues
            G_top = nx.Graph()
            for edge in G.edges():
                u, v = edge
                if u in tops and v in tops:
                    G_top.add_edge(u, v)
            G = G_top
            degs = dict(G.degree())
    
    if not G.nodes:
        return None

    # Optimized centrality calculations
    centrality_metrics = {}
    communities = {}
    bridge_nodes = set()
    
    if mode == "multi" and len(G.nodes()) > 2:
        # Vectorized centrality calculations
        centrality_metrics = calculate_centrality_metrics(G)
        communities = detect_communities(G)
        bridge_nodes = identify_bridge_nodes(G, communities)

    # Optimized layout calculation
    pos = nx.spring_layout(G, k=1.5, iterations=100, seed=42)
    
    # Vectorized edge coordinates
    edge_x, edge_y = [], []
    for u, v in G.edges():
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        edge_x.extend([x0, x1, None])
        edge_y.extend([y0, y1, None])
    
    # Optimized edge trace - darker colors for better printing
    edge_color = '#000080' if mode == "single" else '#666666'  # Navy Blue for single, Dark Gray for multi
    edge_trace = go.Scatter(
        x=edge_x, y=edge_y, mode='lines',
        line=dict(color=edge_color, width=1),
        hoverinfo='none'
    )

    # Optimized node processing
    norm_bname_map = {}
    if bname_map:
        norm_bname_map = {str(k).strip(): str(v).strip() for k, v in bname_map.items() if str(v).strip()}
    
    node_x, node_y, labels, colors, sizes = [], [], [], [], []
    
    for n in G.nodes():
        x, y = pos[n]
        node_x.append(x)
        node_y.append(y)
        
        deg = degs.get(n, 0)
        n_str = str(n).strip()
        label_name = norm_bname_map.get(n_str, n_str)
        
        # Optimized color assignment with enhanced Key Actor highlighting - darker shades for better printing
        if mode == "multi":
            node_color = None
            # Get file count for this node
            file_count = file_counts.get(n_str, 0) if file_counts else 0
            
            if deg == 0:
                if file_count >= 4:
                    node_color = '#8B0000'  # Dark Red - high file presence isolate
                elif file_count >= 3:
                    node_color = '#B8860B'  # Dark Goldenrod - medium file presence isolate
                else:
                    node_color = '#006400'  # Dark Green - regular isolate
            elif n_str in bridge_nodes:
                node_color = '#FF4500'  # Dark Orange - bridge nodes
            elif centrality_metrics and centrality_metrics['pagerank'].get(n_str, 0) > 0.15:
                node_color = '#8B0000'  # Dark Red - very high influence
            elif centrality_metrics and centrality_metrics['pagerank'].get(n_str, 0) > 0.1:
                node_color = '#DC143C'  # Crimson - high influence
            elif centrality_metrics and centrality_metrics['betweenness_centrality'].get(n_str, 0) > 0.1:
                node_color = '#4B0082'  # Indigo - high betweenness
            elif file_count >= 4:
                node_color = '#8B0000'  # Dark Red - high file presence
            elif file_count >= 3:
                node_color = '#B8860B'  # Dark Goldenrod - medium file presence
            else:
                node_color = '#000080'  # Navy Blue - regular nodes
        else:
            if deg == 0:
                node_color = '#006400'  # Dark Green - isolates
            elif highlight_nodes and n_str in map(str, highlight_nodes):
                node_color = '#FF4500'  # Dark Orange - highlights
            else:
                node_color = '#000080'  # Navy Blue - regular nodes
        
        colors.append(node_color)
        
        # Generate label with matching color
        # Initialize variables for both single and multi modes
        file_info = None
        community_info = None
        centrality_info = None
        
        if mode == "multi":
            # Get file information for multi-mode
            if file_counts:
                file_count = file_counts.get(n_str, 0)
                if file_count > 1:
                    file_info = f"{file_count} files"
            
            # Get community information
            if 'louvain' in communities:
                community_id = communities['louvain'].get(n, 0)
                community_info = f"Group {community_id}"
            
            # Get centrality information (PageRank for influence)
            if centrality_metrics:
                centrality_info = centrality_metrics['pagerank'].get(n_str, 0)
        
        lbl = smart_label(label_name, n_str, deg, centrality_info, community_info, file_info, node_color)
        labels.append(lbl)
        
        # Optimized size calculation with enhanced Key Actor sizing
        if mode == "multi":
            # Get file count for this node
            file_count = file_counts.get(n_str, 0) if file_counts else 0
            
            if centrality_metrics:
                pagerank = centrality_metrics['pagerank'].get(n_str, 0)
                betweenness = centrality_metrics['betweenness_centrality'].get(n_str, 0)
                
                # Enhanced size calculation based on multiple factors
                base_size = 15
                influence_boost = pagerank * 50 + betweenness * 30
                file_boost = file_count * 3
                degree_boost = deg * 1.5
                
                size = max(10, min(35, base_size + influence_boost + file_boost + degree_boost))
            else:
                # Fallback size calculation
                base_size = 15
                file_boost = file_count * 3
                degree_boost = deg * 1.5
                size = max(10, min(30, base_size + file_boost + degree_boost))
        else:
            size = max(10, min(30, 15 + deg * 2))
        
        sizes.append(size)

    # Optimized node trace
    node_trace = go.Scatter(
        x=node_x, y=node_y, mode='markers+text',
        hoverinfo='text', text=labels, textposition="middle center",
        marker=dict(size=sizes, color=colors, line_width=2, line_color='white'),
        textfont=dict(size=10),
        hovertemplate='<b>%{text}</b><extra></extra>',
        hoverlabel=dict(
            bgcolor='white',
            bordercolor='black',
            font=dict(color='black', size=12)
        )
    )

    # Optimized figure creation
    fig = go.Figure(data=[edge_trace, node_trace],
                   layout=go.Layout(
                       showlegend=False,
                       hovermode='closest',
                       margin=dict(b=20, l=5, r=5, t=40),
                       xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                       yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                       plot_bgcolor='white'
                   ))

    # Add community shapes if communities are detected
    if mode == "multi" and communities and len(communities) > 0 and show_community_rectangles:
        community_shapes = create_community_shapes(G, pos, communities)
        if community_shapes:
            fig.update_layout(shapes=community_shapes)

    # Optimized layout updates with enhanced legend
    if mode == "multi":
        # Add custom legend traces for Key Actor categories
        legend_traces = []
        
        # Key Key Actor categories
        legend_data = [
            ("Very High Influence (PageRank > 0.15)", '#8B0000'),  # Dark Red
            ("High Influence (PageRank > 0.1)", '#FF6B6B'),        # Light Red
            ("High Betweenness (Bridge Nodes)", '#8B5CF6'),        # Purple
            ("High File Presence (4+ files)", '#DC143C'),          # Crimson
            ("Medium File Presence (3+ files)", '#FFD700'),        # Gold
            ("Bridge Nodes", '#FF8C00'),                           # Dark Orange
            ("Regular Multi-File Nodes", '#3B82F6'),              # Blue
            ("Isolates", '#10B981')                               # Emerald Green
        ]
        
        for name, color in legend_data:
            legend_traces.append(go.Scatter(
                x=[None], y=[None],
                mode='markers',
                marker=dict(size=10, color=color),
                name=name,
                showlegend=True
            ))
        
        fig.add_traces(legend_traces)
        
        fig.update_layout(
            showlegend=True,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=-0.25,
                xanchor="center",
                x=0.5,
                bgcolor='rgba(255,255,255,0.95)',
                bordercolor='rgba(0,0,0,0.3)',
                borderwidth=1,
                font=dict(size=9, color='black'),
                itemsizing='constant'
            ),
            margin=dict(l=20, r=20, t=20, b=120),
            height=1000
        )
    else:
        fig.update_layout(
            showlegend=True,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=-0.15,
                xanchor="center",
                x=0.5,
                bgcolor='rgba(255,255,255,0.95)',
                bordercolor='rgba(0,0,0,0.3)',
                borderwidth=1,
                font=dict(size=10, color='black')
            ),
            margin=dict(l=20, r=20, t=20, b=80),
            height=900
        )

    return fig
