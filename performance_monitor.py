"""
Performance monitoring and optimization utilities for CDR Analysis Platform
"""

import time
import psutil
import logging
import pandas as pd
from functools import wraps
from contextlib import contextmanager
import streamlit as st

logger = logging.getLogger(__name__)

class PerformanceMonitor:
    """Monitor and track performance metrics"""
    
    def __init__(self):
        self.metrics = {}
        self.start_times = {}
    
    def start_timer(self, operation_name):
        """Start timing an operation"""
        self.start_times[operation_name] = time.time()
        if st.session_state.get('performance_logging', False):
            st.info(f"🔄 Starting: {operation_name}")
    
    def end_timer(self, operation_name):
        """End timing an operation and record metrics"""
        if operation_name in self.start_times:
            duration = time.time() - self.start_times[operation_name]
            self.metrics[operation_name] = duration
            
            if st.session_state.get('performance_logging', False):
                st.success(f"✅ Completed: {operation_name} in {duration:.2f}s")
            
            del self.start_times[operation_name]
            return duration
        return 0
    
    def get_memory_usage(self):
        """Get current memory usage"""
        process = psutil.Process()
        memory_info = process.memory_info()
        return {
            'rss': memory_info.rss / 1024 / 1024,  # MB
            'vms': memory_info.vms / 1024 / 1024,  # MB
            'percent': process.memory_percent()
        }
    
    def log_performance(self, operation_name, duration, memory_usage=None):
        """Log performance metrics"""
        if memory_usage is None:
            memory_usage = self.get_memory_usage()
        
        logger.info(f"Performance: {operation_name} took {duration:.2f}s, "
                   f"Memory: {memory_usage['rss']:.1f}MB ({memory_usage['percent']:.1f}%)")
    
    def get_summary(self):
        """Get performance summary"""
        total_time = sum(self.metrics.values())
        memory_usage = self.get_memory_usage()
        
        return {
            'total_time': total_time,
            'operations': self.metrics,
            'memory_usage': memory_usage,
            'slowest_operation': max(self.metrics.items(), key=lambda x: x[1]) if self.metrics else None
        }

# Global performance monitor
monitor = PerformanceMonitor()

def performance_timer(operation_name):
    """Decorator to time function execution"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            monitor.start_timer(operation_name)
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                duration = monitor.end_timer(operation_name)
                monitor.log_performance(operation_name, duration)
        return wrapper
    return decorator

@contextmanager
def performance_context(operation_name):
    """Context manager for timing operations"""
    monitor.start_timer(operation_name)
    try:
        yield
    finally:
        duration = monitor.end_timer(operation_name)
        monitor.log_performance(operation_name, duration)

def optimize_dataframe_memory(df):
    """Optimize DataFrame memory usage"""
    initial_memory = df.memory_usage(deep=True).sum() / 1024 / 1024  # MB
    
    # Optimize numeric columns
    for col in df.select_dtypes(include=['int64', 'float64']).columns:
        if df[col].dtype == 'int64':
            df[col] = pd.to_numeric(df[col], downcast='integer')
        elif df[col].dtype == 'float64':
            df[col] = pd.to_numeric(df[col], downcast='float')
    
    # Optimize string columns
    string_cols = df.select_dtypes(include=['object']).columns
    for col in string_cols:
        if df[col].nunique() / len(df) < 0.5:  # Less than 50% unique values
            df[col] = df[col].astype('category')
    
    final_memory = df.memory_usage(deep=True).sum() / 1024 / 1024  # MB
    memory_saved = initial_memory - final_memory
    
    if memory_saved > 0:
        logger.info(f"Memory optimization: Saved {memory_saved:.1f}MB "
                   f"({(memory_saved/initial_memory)*100:.1f}% reduction)")
    
    return df

def chunk_processing(func, data, chunk_size=10000):
    """Process data in chunks to reduce memory usage"""
    results = []
    total_chunks = (len(data) + chunk_size - 1) // chunk_size
    
    for i in range(0, len(data), chunk_size):
        chunk = data.iloc[i:i+chunk_size]
        result = func(chunk)
        results.append(result)
        
        # Log progress
        chunk_num = (i // chunk_size) + 1
        if st.session_state.get('performance_logging', False):
            st.info(f"📊 Processing chunk {chunk_num}/{total_chunks}")
    
    return pd.concat(results, ignore_index=True) if results else pd.DataFrame()

def enable_performance_logging():
    """Enable performance logging in Streamlit"""
    st.session_state['performance_logging'] = True

def disable_performance_logging():
    """Disable performance logging in Streamlit"""
    st.session_state['performance_logging'] = False

def show_performance_summary():
    """Display performance summary in Streamlit"""
    summary = monitor.get_summary()
    
    if summary['operations']:
        st.subheader("📊 Performance Summary")
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Time", f"{summary['total_time']:.2f}s")
        with col2:
            st.metric("Memory Usage", f"{summary['memory_usage']['rss']:.1f}MB")
        with col3:
            st.metric("Memory %", f"{summary['memory_usage']['percent']:.1f}%")
        
        if summary['slowest_operation']:
            st.info(f"🐌 Slowest operation: {summary['slowest_operation'][0]} "
                   f"({summary['slowest_operation'][1]:.2f}s)")
        
        # Show detailed breakdown
        if st.checkbox("Show detailed performance breakdown"):
            for operation, duration in summary['operations'].items():
                st.text(f"• {operation}: {duration:.2f}s")

# Performance optimization settings
PERFORMANCE_SETTINGS = {
    'ENABLE_MONITORING': True,
    'LOG_MEMORY_USAGE': True,
    'OPTIMIZE_DATAFRAMES': True,
    'USE_CHUNK_PROCESSING': True,
    'CHUNK_SIZE': 10000,
    'MAX_MEMORY_USAGE': 0.8,  # 80% of available memory
} 