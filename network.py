import networkx as nx
import pandas as pd

def build_graph(df, only_nodes=None):
    G = nx.Graph()
    for _, row in df.iterrows():
        a = str(row.get('ANumber', '')).strip()
        b = str(row.get('BNumber', '')).strip()
        if a and b and a.lower() != 'nan' and b.lower() != 'nan':
            G.add_edge(a, b)
    if only_nodes:
        G = G.subgraph(only_nodes).copy()
    return G

def top_n_nodes(G, n=50):
    degrees = sorted(G.degree, key=lambda x: x[1], reverse=True)
    return [node for node, _ in degrees[:n]]

def node_degree_table(G):
    degree_list = sorted(G.degree, key=lambda x: x[1], reverse=True)
    df = pd.DataFrame(degree_list, columns=['Number', 'Degree'])
    df = df.reset_index(drop=True)
    df.insert(0, "#", range(1, 1 + len(df)))
    return df

def node_connections(G, node):
    return list(G.neighbors(node))

def edge_list(G):
    edges = [{"ANumber": u, "BNumber": v} for u, v in G.edges()]
    df = pd.DataFrame(edges)
    df = df.reset_index(drop=True)
    df.insert(0, "#", range(1, 1 + len(df)))
    return df