"""
Performance optimization configuration for CDR Analysis Platform
"""

import pandas as pd

# Caching Configuration
CACHE_TTL = {
    'DATA_LOADING': 3600,      # 1 hour for data loading
    'MAP_GENERATION': 1800,     # 30 minutes for maps
    'GRAPH_ANALYSIS': 1800,     # 30 minutes for graphs
    'ANALYSIS_FUNCTIONS': 1800, # 30 minutes for analysis
    'WATCHLIST': 3600,          # 1 hour for watchlists
}

# Data Processing Configuration
DATA_PROCESSING = {
    'CHUNK_SIZE': 10000,        # Process data in chunks
    'MAX_WORKERS': 4,           # Thread pool size
    'MEMORY_LIMIT': 0.8,        # Use 80% of available memory
}

# Map Generation Configuration
MAP_CONFIG = {
    'MAX_POINTS': 1000,         # Maximum points to display on map
    'DISTANCE_THRESHOLD': 5,    # Default distance threshold (km)
    'TIME_THRESHOLD': 6,        # Default time threshold (hours)
    'ZOOM_LEVELS': {
        'CLOSE': 14,
        'MEDIUM': 12,
        'FAR': 10,
        'VERY_FAR': 8
    }
}

# Graph Analysis Configuration
GRAPH_CONFIG = {
    'MAX_NODES': 100,           # Maximum nodes in graph
    'MAX_EDGES': 500,           # Maximum edges in graph
    'CENTRALITY_SAMPLES': 100,  # Sample size for centrality calculations
    'COMMUNITY_ALGORITHMS': ['louvain', 'label_propagation'],
    'LAYOUT_ITERATIONS': 50,    # Graph layout iterations
}

# Analysis Configuration
ANALYSIS_CONFIG = {
    'TOP_N_CONTACTS': 20,       # Top N contacts to show
    'MIN_DURATION': 10,         # Minimum call duration (seconds)
    'MAX_DURATION': 3600,       # Maximum call duration (seconds)
    'ENTROPY_BINS': 20,         # Number of bins for entropy calculation
    'RECIPROCITY_THRESHOLD': 0.1, # Reciprocity ratio threshold
}

# Memory Optimization
MEMORY_CONFIG = {
    'ENABLE_COMPRESSION': True,
    'USE_CATEGORICAL_DTYPES': True,
    'DROP_UNUSED_COLUMNS': True,
    'OPTIMIZE_NUMERIC_COLUMNS': True,
}

# Performance Monitoring
MONITORING = {
    'ENABLE_PROFILING': False,  # Enable performance profiling
    'LOG_PERFORMANCE': True,    # Log performance metrics
    'TRACK_MEMORY_USAGE': True, # Track memory usage
}

def get_optimization_settings():
    """Get all optimization settings"""
    return {
        'cache_ttl': CACHE_TTL,
        'data_processing': DATA_PROCESSING,
        'map_config': MAP_CONFIG,
        'graph_config': GRAPH_CONFIG,
        'analysis_config': ANALYSIS_CONFIG,
        'memory_config': MEMORY_CONFIG,
        'monitoring': MONITORING,
    }

def optimize_dataframe(df):
    """Apply memory optimizations to DataFrame"""
    if not MEMORY_CONFIG['OPTIMIZE_NUMERIC_COLUMNS']:
        return df
    
    # Optimize numeric columns
    numeric_cols = df.select_dtypes(include=['int64', 'float64']).columns
    for col in numeric_cols:
        if df[col].dtype == 'int64':
            df[col] = pd.to_numeric(df[col], downcast='integer')
        elif df[col].dtype == 'float64':
            df[col] = pd.to_numeric(df[col], downcast='float')
    
    # Optimize string columns
    if MEMORY_CONFIG['USE_CATEGORICAL_DTYPES']:
        string_cols = df.select_dtypes(include=['object']).columns
        for col in string_cols:
            if df[col].nunique() / len(df) < 0.5:  # Less than 50% unique values
                df[col] = df[col].astype('category')
    
    return df

def get_chunk_size(total_size):
    """Calculate optimal chunk size based on data size"""
    if total_size <= DATA_PROCESSING['CHUNK_SIZE']:
        return total_size
    return DATA_PROCESSING['CHUNK_SIZE'] 