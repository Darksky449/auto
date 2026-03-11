# multi_analysis.py

import pandas as pd
from collections import Counter
from analysis_single import is_valid_number, is_valid_imei, is_international_number
import eyecon
from concurrent.futures import ThreadPoolExecutor
import networkx as nx
import numpy as np
from sklearn.cluster import SpectralClustering
import plotly.express as px
import plotly.graph_objects as go

def table_from_set(column_name, items, dfs=None, file_ids=None, title=None, row_limit="All"):
    """
    Build a DataFrame with columns:
      - Ser: sequential index
      - <column_name>
      - CDRs (or Files): comma-separated file_id list, or "Unknown"
      - Eyecon: fetched only for the top `row_limit` rows (if title=="CDRs" and column is a number type)
    """
    files_col = "CDRs" if title == "CDRs" else "Files"
    # Empty case
    if not items:
        return pd.DataFrame(columns=["Ser", column_name, files_col, "Eyecon"])

    # Base DF
    df = pd.DataFrame({column_name: sorted(items)})
    df.insert(0, "Ser", range(1, len(df) + 1))

    # Precompute loc_key on each df for location matching
    loc_key_maps = []
    if dfs:
        for d in dfs:
            d = d.copy()
            if "Time" in d.columns:
                d["dt"] = pd.to_datetime(d["Time"], format="%m/%d/%Y %H:%M", errors="coerce")
            if {"LAT", "LON"}.issubset(d.columns):
                d["loc_key"] = d.apply(
                    lambda row: f"{round(row.LAT,6)},{round(row.LON,6)}"
                    if pd.notnull(row.LAT) and pd.notnull(row.LON)
                    else None,
                    axis=1,
                )
            loc_key_maps.append(d)

    # Helper to find which files contain `item`
    def _find_files(item):
        present = set()
        s_item = str(item)
        for d in loc_key_maps:
            if "file_id" not in d.columns:
                continue

            # LOCATION logic
            if column_name in ("Location/CELL", "LOC", "CELL", "LAT", "LON"):
                # match loc_key
                if "loc_key" in d and s_item in d["loc_key"].astype(str).values:
                    present.add(d["file_id"].iloc[0])
                    continue
                # match any raw loc column
                for col in ("Location/CELL", "LOC", "CELL", "LAT", "LON"):
                    if col in d.columns and s_item in d[col].astype(str).values:
                        present.add(d["file_id"].iloc[0])
                        break

            # NON-LOCATION logic
            else:
                aliases = [column_name] + {
                    "Number": ["ANumber", "BNumber", "A Party", "A Number", "A_party", "ANo", "B Party", "B Number", "B_party", "BNo"],
                    "ANumber": ["A Party", "A Number", "A_party", "ANo"],
                    "BNumber": ["B Party", "B Number", "B_party", "BNo"],
                    "IMEI":    ["Device_ID", "IMEI_No"],
                    "IMSI":    ["IMSI_No"],
                }.get(column_name, [])
                for col in aliases:
                    if col in d.columns and s_item in d[col].astype(str).values:
                        present.add(d["file_id"].iloc[0])
                        break

        return ", ".join(sorted(present)) if present else "Unknown"

    df[files_col] = df[column_name].apply(_find_files)

    # Determine slice for Eyecon lookup
    if title == "CDRs" and column_name in ("ANumber", "BNumber", "Number") and row_limit not in (None, "All"):
        try:
            limit = int(row_limit)
            slice_df = df.head(limit)
        except ValueError:
            slice_df = df
    else:
        slice_df = pd.DataFrame(columns=[column_name])

    # Threaded Eyecon call
    eyecon_map = {}
    if not slice_df.empty:
        uniques = slice_df[column_name].astype(str).unique().tolist()
        with ThreadPoolExecutor(max_workers=4) as executor:
            future = executor.submit(eyecon.fetch_eyecon_results, uniques)
            eyecon_map = future.result()

    # Map Eyecon results back, default to empty string
    # Don't add Eyecon for location-related columns since locations can't have Eyecon data
    if column_name in ("Location/CELL", "LOC", "CELL", "LAT", "LON"):
        # For locations, don't add Eyecon column
        return df
    else:
        df["Eyecon"] = df[column_name].astype(str).map(lambda x: eyecon_map.get(x, ""))
        return df


def common_numbers(dfs, min_files=None, row_limit="All"):
    """
    Return a DataFrame of numbers present in at least `min_files` of the
    provided dfs, with Eyecon only on the top `row_limit` rows.
    """
    if not dfs:
        return pd.DataFrame(columns=["Ser", "Number", "CDRs", "Eyecon"])

    # Count valid numbers per file (not per occurrence)
    counts = Counter()
    for i, df in enumerate(dfs):
        if {"ANumber", "BNumber"}.issubset(df.columns):
            nums = set(df["ANumber"].astype(str)) | set(df["BNumber"].astype(str))
            valid = {n for n in nums if is_valid_number(n)}
            # Count each number only once per file
            for num in valid:
                counts[num] += 1

    # Determine threshold
    threshold = max(2, min_files) if min_files else 2
    commons = [num for num, c in counts.items() if c >= threshold]

    # Use table_from_set to get CDRs column and Eyecon
    df = table_from_set("Number", commons, dfs=dfs, title="CDRs", row_limit=row_limit)
    
    return df


def common_locations(dfs, min_files=None):
    """
    Return a set of location strings present in at least `min_files` of the dfs.
    """
    def _extract(df):
        locs = set()
        if {"LAT", "LON"}.issubset(df.columns):
            for lat, lon in zip(df["LAT"], df["LON"]):
                if pd.notnull(lat) and pd.notnull(lon):
                    locs.add(f"{lat},{lon}")
        for col in ("LOC", "CELL"):
            if col in df.columns:
                locs.update(df[col].dropna().astype(str))
        return locs

    # Count locations per file (not per occurrence)
    counts = Counter()
    for i, df in enumerate(dfs):
        locs = _extract(df)
        # Count each location only once per file
        for loc in locs:
            counts[loc] += 1

    threshold = max(2, min_files) if min_files else 2
    return {loc for loc, c in counts.items() if c >= threshold}


def common_imeis(dfs, min_files=None):
    """
    Return a set of IMEIs present in at least `min_files` of the dfs.
    """
    counts = Counter()
    for i, df in enumerate(dfs):
        if "IMEI" in df.columns:
            valid = {i for i in df["IMEI"].astype(str) if is_valid_imei(i)}
            # Count each IMEI only once per file
            for imei in valid:
                counts[imei] += 1

    threshold = max(2, min_files) if min_files else 2
    return {imei for imei, c in counts.items() if c >= threshold}


def number_file_counts(dfs):
    """
    Return a Counter mapping each valid number to the number of files it appears in.
    """
    counts = Counter()
    for i, df in enumerate(dfs):
        if {"ANumber", "BNumber"}.issubset(df.columns):
            nums = set(df["ANumber"].astype(str)) | set(df["BNumber"].astype(str))
            valid = {n for n in nums if is_valid_number(n)}
            # Count each number only once per file
            for num in valid:
                counts[num] += 1
    return counts


def international_numbers_all(dfs, is_international_fn):
    """
    Concatenate dfs and return a numbered DataFrame of all rows where
    ANumber is valid and BNumber satisfies `is_international_fn`.
    """
    union = pd.concat([df for df in dfs if "BNumber" in df.columns], ignore_index=True)
    if union.empty:
        return pd.DataFrame(columns=["Ser", "ANumber", "AName", "BNumber", "BName", "Type", "Time"])

    union["ANumber"] = union["ANumber"].astype(str)
    union["BNumber"] = union["BNumber"].astype(str)
    mask = union["ANumber"].apply(is_valid_number) & union["BNumber"].apply(is_international_fn)
    df = union[mask][["ANumber", "AName", "BNumber", "BName", "Type", "Time"]].drop_duplicates().reset_index(drop=True)
    df.insert(0, "Ser", range(1, len(df) + 1))
    return df


def watchlist_matches_all(dfs, wl_numbers, wl_imeis, wl_imsis):
    """
    Search all dfs for any ANumber/BNumber/IMEI/IMSI in the provided watchlists.
    Returns a numbered DataFrame of matches.
    """
    union = pd.concat(dfs, ignore_index=True)
    hits = []

    for col, wl in (("ANumber", wl_numbers), ("BNumber", wl_numbers)):
        if col in union.columns:
            for val in set(union[col].astype(str)):
                if val in wl:
                    hits.append({"Match": val, "Type": "Number", "Column": col})

    for col, wl in (("IMEI", wl_imeis), ("IMSI", wl_imsis)):
        if col in union.columns:
            for val in set(union[col].astype(str)):
                if val in wl:
                    hits.append({"Match": val, "Type": col, "Column": col})

    wf = pd.DataFrame(hits)
    if not wf.empty:
        wf.insert(0, "Ser", range(1, len(wf) + 1))
    else:
        wf = pd.DataFrame(columns=["Ser", "Match", "Type", "Column"])
    return wf


def detailed_network_analysis(dfs, min_files=2, top_n=50):
    """
    Perform detailed network analysis for multi-mode CDR analysis.
    Returns comprehensive network metrics and insights.
    """
    if not dfs:
        return pd.DataFrame()
    
    # Build combined graph from all dataframes
    G = nx.Graph()
    file_counts = Counter()
    
    for i, df in enumerate(dfs):
        if {"ANumber", "BNumber"}.issubset(df.columns):
            df_clean = df.dropna(subset=['ANumber', 'BNumber'])
            df_clean = df_clean[df_clean['ANumber'].apply(is_valid_number) & df_clean['BNumber'].apply(is_valid_number)]
            
            # Track unique numbers per file
            file_numbers = set()
            for _, row in df_clean.iterrows():
                a, b = str(row['ANumber']), str(row['BNumber'])
                G.add_edge(a, b)
                file_numbers.add(a)
                file_numbers.add(b)
            
            # Count each number only once per file
            for num in file_numbers:
                file_counts[num] += 1
    
    if len(G.nodes()) < 3:
        return pd.DataFrame()
    
    # Calculate centrality metrics
    centrality_data = []
    
    # Degree centrality
    degree_centrality = nx.degree_centrality(G)
    
    # Betweenness centrality
    try:
        betweenness_centrality = nx.betweenness_centrality(G, k=min(100, len(G.nodes())))
    except:
        betweenness_centrality = {node: 0 for node in G.nodes()}
    
    # Closeness centrality
    try:
        closeness_centrality = nx.closeness_centrality(G)
    except:
        closeness_centrality = {node: 0 for node in G.nodes()}
    
    # Eigenvector centrality
    try:
        eigenvector_centrality = nx.eigenvector_centrality_numpy(G, max_iter=1000)
    except:
        eigenvector_centrality = {node: 0 for node in G.nodes()}
    
    # PageRank
    try:
        pagerank = nx.pagerank(G, alpha=0.85)
    except:
        pagerank = {node: 0 for node in G.nodes()}
    
    # Community detection
    communities = {}
    try:
        import community
        partition = community.best_partition(G)
        communities = partition
    except ImportError:
        communities = {node: 0 for node in G.nodes()}
    
    # Identify bridge nodes
    bridge_nodes = set()
    for node in G.nodes():
        node_community = communities.get(node, 0)
        neighbor_communities = set()
        for neighbor in G.neighbors(node):
            neighbor_community = communities.get(neighbor, 0)
            if neighbor_community != node_community:
                neighbor_communities.add(neighbor_community)
        if len(neighbor_communities) > 1:
            bridge_nodes.add(node)
    
    # Compile results
    for node in G.nodes():
        centrality_data.append({
            'Number': node,
            'Degree': G.degree(node),
            'Degree_Centrality': degree_centrality.get(node, 0),
            'Betweenness_Centrality': betweenness_centrality.get(node, 0),
            'Closeness_Centrality': closeness_centrality.get(node, 0),
            'Eigenvector_Centrality': eigenvector_centrality.get(node, 0),
            'PageRank': pagerank.get(node, 0),
            'Community': communities.get(node, 0),
            'Is_Bridge': node in bridge_nodes,
            'Files_Appear': file_counts.get(node, 0)
        })
    
    # Create DataFrame and sort by PageRank
    df_analysis = pd.DataFrame(centrality_data)
    df_analysis = df_analysis.sort_values('PageRank', ascending=False)
    df_analysis = df_analysis.reset_index(drop=True)
    df_analysis.insert(0, 'Rank', range(1, len(df_analysis) + 1))
    
    return df_analysis

def network_summary_statistics(dfs, min_files=2):
    """
    Generate summary statistics for the network analysis.
    """
    if not dfs:
        return {}
    
    # Build graph
    G = nx.Graph()
    for df in dfs:
        if {"ANumber", "BNumber"}.issubset(df.columns):
            df_clean = df.dropna(subset=['ANumber', 'BNumber'])
            df_clean = df_clean[df_clean['ANumber'].apply(is_valid_number) & df_clean['BNumber'].apply(is_valid_number)]
            
            for _, row in df_clean.iterrows():
                a, b = str(row['ANumber']), str(row['BNumber'])
                G.add_edge(a, b)
    
    if len(G.nodes()) < 2:
        return {}
    
    # Calculate basic metrics
    stats = {
        'Total_Nodes': len(G.nodes()),
        'Total_Edges': len(G.edges()),
        'Average_Degree': sum(dict(G.degree()).values()) / len(G.nodes()),
        'Density': nx.density(G),
        'Connected_Components': nx.number_connected_components(G),
        'Largest_Component_Size': len(max(nx.connected_components(G), key=len)) if nx.connected_components(G) else 0
    }
    
    # Calculate diameter and average path length for largest component
    try:
        largest_cc = max(nx.connected_components(G), key=len)
        if len(largest_cc) > 1:
            subgraph = G.subgraph(largest_cc)
            stats['Diameter'] = nx.diameter(subgraph)
            stats['Average_Path_Length'] = nx.average_shortest_path_length(subgraph)
        else:
            stats['Diameter'] = 0
            stats['Average_Path_Length'] = 0
    except:
        stats['Diameter'] = 0
        stats['Average_Path_Length'] = 0
    
    # Community analysis
    try:
        import community
        partition = community.best_partition(G)
        stats['Number_of_Communities'] = len(set(partition.values()))
        stats['Modularity'] = community.modularity(partition, G)
    except ImportError:
        stats['Number_of_Communities'] = 1
        stats['Modularity'] = 0
    
    return stats

def identify_key_players(dfs, min_files=2, top_n=10):
    """
    Identify key players in the network based on various centrality measures.
    """
    analysis_df = detailed_network_analysis(dfs, min_files, top_n)
    
    if analysis_df.empty:
        return pd.DataFrame()
    
    # Identify different types of key players
    key_players = []
    
    # Top influencers (high PageRank)
    top_influencers = analysis_df.head(top_n)[['Number', 'PageRank', 'Files_Appear']].copy()
    top_influencers['Role'] = 'Top Influencer'
    key_players.append(top_influencers)
    
    # Bridge nodes
    bridge_nodes = analysis_df[analysis_df['Is_Bridge'] == True][['Number', 'Betweenness_Centrality', 'Files_Appear']].copy()
    bridge_nodes['Role'] = 'Bridge Node'
    key_players.append(bridge_nodes)
    
    # High betweenness nodes
    high_betweenness = analysis_df[analysis_df['Betweenness_Centrality'] > 0.1][['Number', 'Betweenness_Centrality', 'Files_Appear']].copy()
    high_betweenness['Role'] = 'High Betweenness'
    key_players.append(high_betweenness)
    
    # Multi-file nodes
    multi_file_nodes = analysis_df[analysis_df['Files_Appear'] >= min_files][['Number', 'Files_Appear', 'PageRank']].copy()
    multi_file_nodes['Role'] = 'Multi-File Node'
    key_players.append(multi_file_nodes)
    
    if key_players:
        result = pd.concat(key_players, ignore_index=True)
        result = result.drop_duplicates(subset=['Number'])
        return result
    else:
        return pd.DataFrame()

def create_centrality_charts(dfs, min_files=2):
    """
    Create visualization charts for centrality analysis.
    """
    analysis_df = detailed_network_analysis(dfs, min_files, top_n=50)
    
    if analysis_df.empty:
        return None, None, None
    
    # Centrality distribution charts
    centrality_cols = ['Degree_Centrality', 'Betweenness_Centrality', 'Closeness_Centrality', 'PageRank']
    
    # Distribution plots
    fig_dist = go.Figure()
    for col in centrality_cols:
        if col in analysis_df.columns:
            fig_dist.add_trace(go.Histogram(
                x=analysis_df[col],
                name=col.replace('_', ' '),
                opacity=0.7
            ))
    
    fig_dist.update_layout(
        title="Centrality Distributions",
        xaxis_title="Centrality Value",
        yaxis_title="Frequency",
        barmode='overlay'
    )
    
    # Scatter plot of PageRank vs Betweenness
    fig_scatter = px.scatter(
        analysis_df.head(20),
        x='PageRank',
        y='Betweenness_Centrality',
        size='Degree',
        color='Is_Bridge',
        hover_data=['Number', 'Files_Appear'],
        title="PageRank vs Betweenness Centrality (Top 20 Nodes)"
    )
    
    # Community analysis
    if 'Community' in analysis_df.columns:
        community_counts = analysis_df['Community'].value_counts()
        fig_community = px.pie(
            values=community_counts.values,
            names=[f"Community {i}" for i in community_counts.index],
            title="Community Distribution"
        )
    else:
        fig_community = None
    
    return fig_dist, fig_scatter, fig_community

def create_network_insights(dfs, min_files=2):
    """
    Generate insights and recommendations based on network analysis.
    """
    analysis_df = detailed_network_analysis(dfs, min_files, top_n=50)
    stats = network_summary_statistics(dfs, min_files)
    
    if analysis_df.empty or not stats:
        return []
    
    insights = []
    
    # Network structure insights
    if stats.get('Density', 0) < 0.1:
        insights.append("🔍 **Sparse Network**: Low density suggests limited direct connections between nodes.")
    elif stats.get('Density', 0) > 0.5:
        insights.append("🔗 **Dense Network**: High density indicates many direct connections.")
    
    if stats.get('Connected_Components', 0) > 1:
        insights.append("📦 **Fragmented Network**: Multiple disconnected components detected.")
    
    # Key player insights
    bridge_nodes = analysis_df[analysis_df['Is_Bridge'] == True]
    if not bridge_nodes.empty:
        insights.append(f"🌉 **Bridge Nodes**: {len(bridge_nodes)} nodes connect different communities.")
    
    high_centrality = analysis_df[analysis_df['PageRank'] > 0.1]
    if not high_centrality.empty:
        insights.append(f"⭐ **High Influence**: {len(high_centrality)} nodes show high centrality scores.")
    
    # Multi-file insights
    multi_file = analysis_df[analysis_df['Files_Appear'] >= min_files]
    if not multi_file.empty:
        insights.append(f"📁 **Cross-File Activity**: {len(multi_file)} numbers appear across multiple files.")
    
    # Community insights
    if 'Community' in analysis_df.columns:
        community_count = analysis_df['Community'].nunique()
        if community_count > 1:
            insights.append(f"👥 **Community Structure**: {community_count} distinct communities identified.")
    
    return insights

def temporal_network_analysis(dfs, min_files=2):
    """
    Analyze how network connections evolve over time.
    """
    if not dfs:
        return pd.DataFrame()
    
    # Combine all data with time information
    all_data = []
    for i, df in enumerate(dfs):
        if {"ANumber", "BNumber", "Time"}.issubset(df.columns):
            df_copy = df.copy()
            df_copy['file_id'] = f"File_{i+1}"
            df_copy['dt'] = pd.to_datetime(df_copy['Time'], errors='coerce')
            all_data.append(df_copy)
    
    if not all_data:
        return pd.DataFrame()
    
    combined_df = pd.concat(all_data, ignore_index=True)
    combined_df = combined_df.dropna(subset=['ANumber', 'BNumber', 'dt'])
    combined_df = combined_df[combined_df['ANumber'].apply(is_valid_number) & combined_df['BNumber'].apply(is_valid_number)]
    
    # Group by time periods (daily, weekly, monthly)
    combined_df['date'] = combined_df['dt'].dt.date
    combined_df['week'] = combined_df['dt'].dt.isocalendar().week
    combined_df['month'] = combined_df['dt'].dt.month
    
    temporal_data = []
    
    # Analyze by date
    for date, group in combined_df.groupby('date'):
        G = nx.Graph()
        for _, row in group.iterrows():
            G.add_edge(str(row['ANumber']), str(row['BNumber']))
        
        if len(G.nodes()) > 1:
            temporal_data.append({
                'Date': date,
                'Nodes': len(G.nodes()),
                'Edges': len(G.edges()),
                'Density': nx.density(G) if len(G.nodes()) > 1 else 0,
                'Components': nx.number_connected_components(G),
                'Period': 'Daily'
            })
    
    return pd.DataFrame(temporal_data)

def export_network_analysis(dfs, min_files=2, top_n=50):
    """
    Export comprehensive network analysis results for reporting.
    """
    results = {}
    
    # Basic network statistics
    stats = network_summary_statistics(dfs, min_files)
    results['network_statistics'] = stats
    
    # Detailed centrality analysis
    detailed_analysis = detailed_network_analysis(dfs, min_files, top_n)
    results['centrality_analysis'] = detailed_analysis.to_dict('records') if not detailed_analysis.empty else []
    
    # Key players
    key_players = identify_key_players(dfs, min_files, top_n)
    results['key_players'] = key_players.to_dict('records') if not key_players.empty else []
    
    # Network insights
    insights = create_network_insights(dfs, min_files)
    results['insights'] = insights
    
    # Temporal analysis
    temporal_data = temporal_network_analysis(dfs, min_files)
    results['temporal_analysis'] = temporal_data.to_dict('records') if not temporal_data.empty else []
    
    return results

def generate_network_report(dfs, min_files=2, top_n=50):
    """
    Generate a comprehensive network analysis report.
    """
    analysis_results = export_network_analysis(dfs, min_files, top_n)
    
    report_sections = []
    
    # Executive Summary
    stats = analysis_results.get('network_statistics', {})
    if stats:
        summary = f"""
## Network Analysis Executive Summary

**Network Overview:**
- Total Nodes: {stats.get('Total_Nodes', 0)}
- Total Edges: {stats.get('Total_Edges', 0)}
- Network Density: {stats.get('Density', 0):.3f}
- Connected Components: {stats.get('Connected_Components', 0)}
- Communities Detected: {stats.get('Number_of_Communities', 0)}

**Key Metrics:**
- Average Degree: {stats.get('Average_Degree', 0):.2f}
- Network Diameter: {stats.get('Diameter', 0)}
- Average Path Length: {stats.get('Average_Path_Length', 0):.2f}
- Modularity: {stats.get('Modularity', 0):.3f}
        """
        report_sections.append(summary)
    
    # Key Players Section
    key_players = analysis_results.get('key_players', [])
    if key_players:
        players_section = """
## Key Players Analysis

The following nodes have been identified as key players in the network:
        """
        for player in key_players[:10]:  # Top 10
            players_section += f"\n- **{player.get('Number', 'Unknown')}**: {player.get('Role', 'Unknown')}"
        report_sections.append(players_section)
    
    # Insights Section
    insights = analysis_results.get('insights', [])
    if insights:
        insights_section = """
## Network Insights

        """
        for insight in insights:
            insights_section += f"\n{insight}"
        report_sections.append(insights_section)
    
    # Detailed Analysis Section
    centrality_data = analysis_results.get('centrality_analysis', [])
    if centrality_data:
        detailed_section = """
## Detailed Centrality Analysis

Top 10 nodes by PageRank:
        """
        for i, node in enumerate(centrality_data[:10]):
            detailed_section += f"""
{i+1}. **{node.get('Number', 'Unknown')}**
   - PageRank: {node.get('PageRank', 0):.3f}
   - Betweenness: {node.get('Betweenness_Centrality', 0):.3f}
   - Degree: {node.get('Degree', 0)}
   - Files: {node.get('Files_Appear', 0)}
   - Bridge Node: {'Yes' if node.get('Is_Bridge', False) else 'No'}
            """
        report_sections.append(detailed_section)
    
    return "\n".join(report_sections)

def create_network_dashboard_charts(dfs, min_files=2, top_n=50):
    """
    Create comprehensive visual dashboard for network analysis - NO TEXT/TABLES.
    """
    if not dfs:
        return []
    
    charts = []
    
    # 1. Network Overview Chart
    stats = network_summary_statistics(dfs, min_files)
    if stats:
        overview_data = {
            'Metric': ['Nodes', 'Edges', 'Density', 'Components', 'Communities'],
            'Value': [
                stats.get('Total_Nodes', 0),
                stats.get('Total_Edges', 0),
                round(stats.get('Density', 0), 3),
                stats.get('Connected_Components', 0),
                stats.get('Number_of_Communities', 0)
            ]
        }
        overview_df = pd.DataFrame(overview_data)
        overview_fig = px.bar(overview_df, x='Metric', y='Value', 
                             title="Network Overview Metrics",
                             color='Value', color_continuous_scale='viridis')
        charts.append(overview_fig)
    
    # 2. Centrality Distribution Chart
    detailed_analysis = detailed_network_analysis(dfs, min_files, top_n)
    if not detailed_analysis.empty:
        centrality_cols = ['PageRank', 'Betweenness_Centrality', 'Closeness_Centrality', 'Degree_Centrality']
        centrality_data = []
        for col in centrality_cols:
            if col in detailed_analysis.columns:
                centrality_data.extend([
                    {'Centrality_Type': col.replace('_', ' '), 'Value': val}
                    for val in detailed_analysis[col].head(20)
                ])
        
        if centrality_data:
            centrality_df = pd.DataFrame(centrality_data)
            centrality_fig = px.box(centrality_df, x='Centrality_Type', y='Value',
                                   title="Centrality Distributions (Top 20 Nodes)",
                                   color='Centrality_Type')
            charts.append(centrality_fig)
    
    # 3. Key Players Network Chart
    key_players = identify_key_players(dfs, min_files, top_n)
    if not key_players.empty:
        key_players_fig = px.scatter(key_players, x='PageRank', y='Betweenness_Centrality',
                                    size='Files_Appear', color='Role',
                                    hover_data=['Number'],
                                    title="Key Players Analysis")
        charts.append(key_players_fig)
    
    # 4. Community Distribution Chart
    if not detailed_analysis.empty and 'Community' in detailed_analysis.columns:
        community_counts = detailed_analysis['Community'].value_counts()
        community_fig = px.pie(values=community_counts.values,
                              names=[f"Community {i}" for i in community_counts.index],
                              title="Community Distribution")
        charts.append(community_fig)
    
    # 5. File Presence Chart
    file_counts = number_file_counts(dfs)
    if file_counts:
        file_data = pd.DataFrame([
            {'Number': num, 'Files': count}
            for num, count in file_counts.most_common(20)
        ])
        file_fig = px.bar(file_data, x='Number', y='Files',
                          title="Numbers by File Presence (Top 20)",
                          color='Files', color_continuous_scale='plasma')
        charts.append(file_fig)
    
    # 6. Temporal Network Evolution
    temporal_data = temporal_network_analysis(dfs, min_files)
    if not temporal_data.empty:
        temporal_fig = px.line(temporal_data, x='Date', y=['Nodes', 'Edges'],
                              title="Network Evolution Over Time",
                              labels={'value': 'Count', 'variable': 'Metric'})
        charts.append(temporal_fig)
    
    # 7. Bridge vs Regular Nodes Chart
    if not detailed_analysis.empty and 'Is_Bridge' in detailed_analysis.columns:
        bridge_stats = detailed_analysis.groupby('Is_Bridge').agg({
            'PageRank': 'mean',
            'Betweenness_Centrality': 'mean',
            'Degree': 'mean'
        }).reset_index()
        
        bridge_fig = px.bar(bridge_stats, x='Is_Bridge', y=['PageRank', 'Betweenness_Centrality'],
                           title="Bridge vs Regular Nodes Comparison",
                           barmode='group')
        charts.append(bridge_fig)
    
    return charts

def create_centrality_heatmap(dfs, min_files=2, top_n=20):
    """
    Create centrality heatmap for visual comparison.
    """
    detailed_analysis = detailed_network_analysis(dfs, min_files, top_n)
    
    if detailed_analysis.empty:
        return None
    
    # Select top nodes and centrality metrics
    top_nodes = detailed_analysis.head(top_n)
    centrality_cols = ['PageRank', 'Betweenness_Centrality', 'Closeness_Centrality', 'Degree_Centrality']
    
    # Prepare data for heatmap
    heatmap_data = []
    for _, row in top_nodes.iterrows():
        for col in centrality_cols:
            if col in row:
                heatmap_data.append({
                    'Node': row['Number'],
                    'Centrality': col.replace('_', ' '),
                    'Value': row[col]
                })
    
    if heatmap_data:
        heatmap_df = pd.DataFrame(heatmap_data)
        heatmap_fig = px.imshow(
            heatmap_df.pivot(index='Node', columns='Centrality', values='Value'),
            title=f"Centrality Heatmap (Top {top_n} Nodes)",
            color_continuous_scale='viridis',
            aspect='auto'
        )
        return heatmap_fig
    
    return None

def create_network_insights_chart(dfs, min_files=2):
    """
    Create visual insights chart instead of text.
    """
    analysis_df = detailed_network_analysis(dfs, min_files, top_n=50)
    stats = network_summary_statistics(dfs, min_files)
    
    if analysis_df.empty or not stats:
        return None
    
    # Create insights data for visualization
    insights_data = []
    
    # Network density insight
    density = stats.get('Density', 0)
    if density < 0.1:
        insights_data.append({'Insight': 'Sparse Network', 'Value': density, 'Category': 'Structure'})
    elif density > 0.5:
        insights_data.append({'Insight': 'Dense Network', 'Value': density, 'Category': 'Structure'})
    else:
        insights_data.append({'Insight': 'Moderate Density', 'Value': density, 'Category': 'Structure'})
    
    # Bridge nodes insight
    bridge_nodes = analysis_df[analysis_df['Is_Bridge'] == True]
    if not bridge_nodes.empty:
        insights_data.append({'Insight': 'Bridge Nodes', 'Value': len(bridge_nodes), 'Category': 'Key Players'})
    
    # High centrality nodes
    high_centrality = analysis_df[analysis_df['PageRank'] > 0.1]
    if not high_centrality.empty:
        insights_data.append({'Insight': 'High Influence', 'Value': len(high_centrality), 'Category': 'Key Players'})
    
    # Multi-file nodes
    multi_file = analysis_df[analysis_df['Files_Appear'] >= min_files]
    if not multi_file.empty:
        insights_data.append({'Insight': 'Cross-File Activity', 'Value': len(multi_file), 'Category': 'Activity'})
    
    # Communities
    if 'Community' in analysis_df.columns:
        community_count = analysis_df['Community'].nunique()
        insights_data.append({'Insight': 'Communities', 'Value': community_count, 'Category': 'Structure'})
    
    if insights_data:
        insights_df = pd.DataFrame(insights_data)
        insights_fig = px.bar(insights_df, x='Insight', y='Value', color='Category',
                             title="Network Insights Summary",
                             color_discrete_sequence=['#1f77b4', '#ff7f0e', '#2ca02c'])
        return insights_fig
    
    return None

def identify_influencers_across_files(dfs, min_files=2, top_n=20):
    """
    Identify key influencers (mobile numbers) across multiple files based on:
    - Activity level (number of connections)
    - Cross-file presence
    - Influence in communication patterns
    """
    if not dfs:
        return pd.DataFrame()
    
    # Build comprehensive activity tracking
    number_activity = {}
    file_presence = {}
    connection_counts = {}
    
    for file_idx, df in enumerate(dfs):
        if {"ANumber", "BNumber"}.issubset(df.columns):
            df_clean = df.dropna(subset=['ANumber', 'BNumber'])
            df_clean = df_clean[df_clean['ANumber'].apply(is_valid_number) & df_clean['BNumber'].apply(is_valid_number)]
            
            # Track activity per file
            file_numbers = set()
            for _, row in df_clean.iterrows():
                a, b = str(row['ANumber']), str(row['BNumber'])
                
                # Initialize tracking
                if a not in number_activity:
                    number_activity[a] = {'calls_made': 0, 'calls_received': 0, 'total_connections': 0, 'files': set()}
                if b not in number_activity:
                    number_activity[b] = {'calls_made': 0, 'calls_received': 0, 'total_connections': 0, 'files': set()}
                
                # Track activity
                number_activity[a]['calls_made'] += 1
                number_activity[b]['calls_received'] += 1
                number_activity[a]['total_connections'] += 1
                number_activity[b]['total_connections'] += 1
                
                # Track file presence
                number_activity[a]['files'].add(file_idx)
                number_activity[b]['files'].add(file_idx)
                file_numbers.add(a)
                file_numbers.add(b)
            
            # Count file presence
            for num in file_numbers:
                if num not in file_presence:
                    file_presence[num] = 0
                file_presence[num] += 1
    
    # Calculate influence scores
    influencers_data = []
    for number, activity in number_activity.items():
        if len(activity['files']) >= min_files:  # Only consider numbers in multiple files
            # Calculate influence score based on multiple factors
            influence_score = (
                activity['total_connections'] * 0.3 +  # Activity weight
                len(activity['files']) * 0.4 +        # Cross-file presence weight
                (activity['calls_made'] + activity['calls_received']) * 0.3  # Communication weight
            )
            
            influencers_data.append({
                'Mobile_Number': number,
                'Total_Connections': activity['total_connections'],
                'Calls_Made': activity['calls_made'],
                'Calls_Received': activity['calls_received'],
                'Files_Present': len(activity['files']),
                'Influence_Score': round(influence_score, 3),
                'Activity_Level': 'High' if activity['total_connections'] > 10 else 'Medium' if activity['total_connections'] > 5 else 'Low'
            })
    
    # Sort by influence score and create DataFrame
    influencers_df = pd.DataFrame(influencers_data)
    if not influencers_df.empty:
        influencers_df = influencers_df.sort_values('Influence_Score', ascending=False).head(top_n)
        influencers_df = influencers_df.reset_index(drop=True)
        influencers_df.insert(0, 'Rank', range(1, len(influencers_df) + 1))
    
    return influencers_df

def analyze_influencer_relationships(dfs, min_files=2, top_n=15):
    """
    Analyze relationships between top influencers across files.
    """
    if not dfs:
        return pd.DataFrame()
    
    # Get top influencers
    influencers = identify_influencers_across_files(dfs, min_files, top_n)
    if influencers.empty:
        return pd.DataFrame()
    
    top_numbers = set(influencers['Mobile_Number'].tolist())
    
    # Analyze relationships between influencers
    relationships = []
    
    for file_idx, df in enumerate(dfs):
        if {"ANumber", "BNumber"}.issubset(df.columns):
            df_clean = df.dropna(subset=['ANumber', 'BNumber'])
            df_clean = df_clean[df_clean['ANumber'].apply(is_valid_number) & df_clean['BNumber'].apply(is_valid_number)]
            
            for _, row in df_clean.iterrows():
                a, b = str(row['ANumber']), str(row['BNumber'])
                
                # Only track relationships between influencers
                if a in top_numbers and b in top_numbers and a != b:
                    # Find existing relationship or create new one
                    existing_rel = None
                    for rel in relationships:
                        if (rel['Influencer_A'] == a and rel['Influencer_B'] == b) or \
                           (rel['Influencer_A'] == b and rel['Influencer_B'] == a):
                            existing_rel = rel
                            break
                    
                    if existing_rel:
                        existing_rel['Connection_Count'] += 1
                        existing_rel['Files'].add(file_idx)
                    else:
                        relationships.append({
                            'Influencer_A': a,
                            'Influencer_B': b,
                            'Connection_Count': 1,
                            'Files': {file_idx},
                            'Relationship_Strength': 'Strong' if len(top_numbers) <= 10 else 'Medium'
                        })
    
    # Create relationship DataFrame
    if relationships:
        rel_df = pd.DataFrame(relationships)
        rel_df['Files_Count'] = rel_df['Files'].apply(len)
        rel_df['Files'] = rel_df['Files'].apply(lambda x: ', '.join([f'File_{i+1}' for i in sorted(x)]))
        rel_df = rel_df.sort_values('Connection_Count', ascending=False)
        rel_df = rel_df.reset_index(drop=True)
        rel_df.insert(0, 'Rank', range(1, len(rel_df) + 1))
        return rel_df
    
    return pd.DataFrame()

def create_influencer_visualization(dfs, min_files=2, top_n=20):
    """
    Create visualizations focused on influencers and their relationships.
    """
    charts = []
    
    # 1. Top Influencers Chart
    influencers = identify_influencers_across_files(dfs, min_files, top_n)
    if not influencers.empty:
        # Influencers by activity level
        activity_fig = px.scatter(influencers, x='Total_Connections', y='Influence_Score',
                                 size='Files_Present', color='Activity_Level',
                                 hover_data=['Mobile_Number', 'Calls_Made', 'Calls_Received'],
                                 title="Top Influencers - Size = Files Present, Color = Activity Level")
        charts.append(activity_fig)
        
        # Influencers ranking chart
        ranking_fig = px.bar(influencers.head(10), x='Mobile_Number', y='Influence_Score',
                            color='Files_Present', title="Top 10 Influencers by Influence Score",
                            hover_data=['Total_Connections', 'Calls_Made', 'Calls_Received'])
        charts.append(ranking_fig)
    
    # 2. Influencer Relationships Chart
    relationships = analyze_influencer_relationships(dfs, min_files, top_n//2)
    if not relationships.empty:
        # Relationship strength chart
        rel_fig = px.scatter(relationships, x='Connection_Count', y='Files_Count',
                            size='Connection_Count', color='Relationship_Strength',
                            hover_data=['Influencer_A', 'Influencer_B', 'Files'],
                            title="Influencer Relationships - Size = Connections, Color = Strength")
        charts.append(rel_fig)
    
    # 3. Cross-file Activity Chart
    if not influencers.empty:
        cross_file_fig = px.bar(influencers, x='Mobile_Number', y='Files_Present',
                               color='Total_Connections', title="Cross-File Activity of Influencers",
                               hover_data=['Influence_Score', 'Calls_Made', 'Calls_Received'])
        charts.append(cross_file_fig)
    
    return charts

def create_influencer_network_graph(dfs, min_files=2, top_n=15):
    """
    Create a focused network graph showing only influencers and their relationships.
    """
    import networkx as nx
    import plotly.graph_objects as go
    
    # Get influencers and their relationships
    influencers = identify_influencers_across_files(dfs, min_files, top_n)
    relationships = analyze_influencer_relationships(dfs, min_files, top_n)
    
    if influencers.empty:
        return None
    
    # Build network graph
    G = nx.Graph()
    
    # Add influencer nodes
    for _, row in influencers.iterrows():
        number = row['Mobile_Number']
        G.add_node(number, 
                  influence_score=row['Influence_Score'],
                  connections=row['Total_Connections'],
                  files=row['Files_Present'],
                  activity=row['Activity_Level'])
    
    # Add relationship edges
    for _, rel in relationships.iterrows():
        G.add_edge(rel['Influencer_A'], rel['Influencer_B'], 
                  weight=rel['Connection_Count'],
                  files=rel['Files_Count'])
    
    if not G.nodes:
        return None
    
    # Calculate layout
    pos = nx.spring_layout(G, k=1, iterations=50, seed=42)
    
    # Create edge traces
    edge_x, edge_y = [], []
    edge_weights = []
    for edge in G.edges(data=True):
        x0, y0 = pos[edge[0]]
        x1, y1 = pos[edge[1]]
        edge_x.extend([x0, x1, None])
        edge_y.extend([y0, y1, None])
        edge_weights.append(edge[2].get('weight', 1))
    
    edge_trace = go.Scatter(
        x=edge_x, y=edge_y,
        line=dict(width=2, color='#666666'),  # Darker gray for better printing
        hoverinfo='none',
        mode='lines'
    )
    
    # Create node traces
    node_x, node_y = [], []
    node_text = []
    node_sizes = []
    node_colors = []
    
    for node in G.nodes():
        x, y = pos[node]
        node_x.append(x)
        node_y.append(y)
        
        node_data = G.nodes[node]
        influence_score = node_data.get('influence_score', 0)
        connections = node_data.get('connections', 0)
        files = node_data.get('files', 0)
        activity = node_data.get('activity', 'Low')
        
        # Node label with mobile number prominently displayed
        node_text.append(f"<b>{node}</b><br>Influence: {influence_score}<br>Connections: {connections}<br>Files: {files}<br>Activity: {activity}")
        
        # Node size based on influence score
        node_sizes.append(15 + influence_score * 50)
        
        # Node color based on activity level - darker shades for better printing
        color_map = {'High': '#8B0000', 'Medium': '#FF4500', 'Low': '#000080'}  # Dark red, dark orange, navy blue
        node_colors.append(color_map.get(activity, '#000080'))
    
    node_trace = go.Scatter(
        x=node_x, y=node_y,
        mode='markers+text',
        hoverinfo='text',
        text=node_text,
        textposition='top center',
        marker=dict(
            size=node_sizes,
            color=node_colors,
            line=dict(color='white', width=2)
        ),
        textfont=dict(size=10, color='black')
    )
    
    # Create figure
    fig = go.Figure(data=[edge_trace, node_trace],
                   layout=go.Layout(
                       showlegend=False,
                       hovermode='closest',
                       margin=dict(b=20, l=5, r=5, t=40),
                       xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                       yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                       plot_bgcolor='white',
                       title="Influencer Network - Mobile Numbers and Relationships"
                   ))
    
    return fig
