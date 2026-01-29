import os
import requests
import json
from typing import Optional, Any, Dict, List
from mcp.server.fastmcp import FastMCP

# Initialize FastMCP server
mcp = FastMCP("CourtListener")

# Configuration
CL_API_BASE = "https://www.courtlistener.com/api/rest/v4"
CL_TOKEN = os.environ.get("COURTLISTENER_API_TOKEN")

# Filter Schema (Loaded from file)
try:
    current_dir = os.path.dirname(os.path.abspath(__file__))
    filter_path = os.path.join(current_dir, "filters.json")
    with open(filter_path, "r") as f:
        FILTER_SCHEMA = json.load(f)
except FileNotFoundError:
    FILTER_SCHEMA = {}

# Endpoints requiring filter validation
VALIDATION_ENDPOINTS = set(FILTER_SCHEMA.keys())

# Mapping user-friendly names to API endpoints if needed
ENDPOINT_MAPPING = {
    "citations": "opinions-cited",
    "opinion-clusters": "clusters",
    "audio-files": "audio",
}

def _validate_params(endpoint: str, params: Dict[str, Any]) -> List[str]:
    """
    Validates parameters against the endpoint's allowed filters.
    Returns a list of warning messages for invalid parameters.
    """
    resolved_endpoint = ENDPOINT_MAPPING.get(endpoint, endpoint)
    
    # If not in schema, skip validation
    if resolved_endpoint not in FILTER_SCHEMA:
        return []

    allowed_filters = FILTER_SCHEMA[resolved_endpoint]
    warnings = []
    
    for param in params.keys():
        # Skip standard params
        if param in ["page", "cursor", "format", "fields", "omit", "order_by"]:
            continue
            
        # Logic to check param against allowed_filters
        
        # 1. Exact match in top-level keys
        if param in allowed_filters:
            continue
            
        # 2. Lookup match (e.g. date_filed__gte)
        parts = param.split("__")
        base_field = parts[0]
        
        if base_field not in allowed_filters:
            warnings.append(f"Field '{base_field}' (in '{param}') is not a valid filter for endpoint '{endpoint}'.")
            continue
            
        field_meta = allowed_filters[base_field]
        lookup_types = field_meta.get("lookup_types", [])
        
        if len(parts) > 1:
            suffix = parts[-1]
            
            # If lookup_types is a string (e.g. "See available filters..."), it is a relation.
            # We skip deep validation for relations to avoid complexity.
            if isinstance(lookup_types, str):
                continue
                
            # If suffix is in allowed lookup types, it is valid.
            if suffix in lookup_types:
                continue
            
            # If suffix is NOT in lookup_types, check if the field itself is a relation (nested filter)
            # Heuristic: If lookup_types is a string or type contains 'RelatedFilter'
            type_name = field_meta.get("type", "")
            if "RelatedFilter" in type_name or isinstance(lookup_types, str):
                continue
            
            # Otherwise, it's an invalid lookup on a scalar field
            warnings.append(f"Lookup '{suffix}' (in '{param}') is not allowed for field '{base_field}' on endpoint '{endpoint}'. Allowed: {lookup_types}")

    return warnings

def _get(endpoint: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
    """Helper to perform GET requests to CourtListener API."""
    if params is None:
        params = {}
        
    # Validate params
    warnings = _validate_params(endpoint, params)
    
    headers = {"Authorization": f"Token {CL_TOKEN}"} if CL_TOKEN else {}
    url = f"{CL_API_BASE}/{endpoint}/"
    
    try:
        response = requests.get(url, headers=headers, params=params)
        response.raise_for_status()
        data = response.json()
        if warnings:
            if isinstance(data, dict):
                data["_warnings"] = warnings
        return data
    except requests.exceptions.HTTPError as e:
        return {"error": str(e), "status_code": e.response.status_code, "content": e.response.text, "_warnings": warnings}
    except Exception as e:
        return {"error": str(e), "_warnings": warnings}

# --- Specific Tools for Major Endpoints ---

@mcp.tool()
def search_dockets(
    docket_number: Optional[str] = None,
    case_name: Optional[str] = None,
    court: Optional[str] = None,
    date_filed__gte: Optional[str] = None,
    date_filed__lte: Optional[str] = None,
    date_terminated__gte: Optional[str] = None,
    date_terminated__lte: Optional[str] = None,
    nature_of_suit: Optional[str] = None,
    assigned_to: Optional[str] = None,
    referred_to: Optional[str] = None,
    party: Optional[str] = None,
    page: int = 1,
) -> Dict[str, Any]:
    """
    Search for dockets.
    """
    params = {k: v for k, v in locals().items() if v is not None}
    return _get("dockets", params)

@mcp.tool()
def search_opinions(
    case_name: Optional[str] = None,
    docket_number: Optional[str] = None,
    court: Optional[str] = None,
    date_filed__gte: Optional[str] = None,
    date_filed__lte: Optional[str] = None,
    author: Optional[str] = None,
    joined_by: Optional[str] = None,
    citation: Optional[str] = None,
    precedential_status: Optional[str] = None,
    page: int = 1,
) -> Dict[str, Any]:
    """
    Search for opinions/clusters.
    """
    params = {k: v for k, v in locals().items() if v is not None}
    
    # Remap convenience params to actual API filters
    if docket_number:
        params['docket__docket_number'] = docket_number
        del params['docket_number']
    if court:
        params['docket__court'] = court
        del params['court']
    if case_name:
        params['case_name__icontains'] = case_name
        del params['case_name']
        
    return _get("clusters", params)

@mcp.tool()
def search_people(
    name_last: Optional[str] = None,
    name_first: Optional[str] = None,
    name_middle: Optional[str] = None,
    name_suffix: Optional[str] = None,
    date_dob__gte: Optional[str] = None,
    date_dob__lte: Optional[str] = None,
    is_alias_of: Optional[str] = None,
    location_city: Optional[str] = None, 
    location_state: Optional[str] = None, 
    page: int = 1,
) -> Dict[str, Any]:
    """
    Search for people.
    """
    params = {k: v for k, v in locals().items() if v is not None}
    return _get("people", params)

@mcp.tool()
def search_audio(
    docket_number: Optional[str] = None,
    case_name: Optional[str] = None,
    court: Optional[str] = None,
    date_created__gte: Optional[str] = None,
    date_created__lte: Optional[str] = None,
    page: int = 1,
) -> Dict[str, Any]:
    """
    Search for oral argument audio.
    """
    params = {k: v for k, v in locals().items() if v is not None}
    if docket_number:
        params['docket__docket_number'] = docket_number
        del params['docket_number']
    if case_name:
        params['docket__case_name__icontains'] = case_name 
        del params['case_name']
    if court:
        params['docket__court'] = court
        del params['court']
        
    return _get("audio", params)

@mcp.tool()
def search_recap_documents(
    pacer_doc_id: Optional[str] = None,
    docket_number: Optional[str] = None,
    court: Optional[str] = None,
    document_type: Optional[str] = None,
    is_available: Optional[bool] = None,
    page: int = 1,
) -> Dict[str, Any]:
    """
    Search for RECAP documents.
    """
    params = {k: v for k, v in locals().items() if v is not None}
    if docket_number:
        params['docket_entry__docket__docket_number'] = docket_number
        del params['docket_number']
    if court:
        params['docket_entry__docket__court'] = court
        del params['court']
        
    return _get("recap-documents", params)

@mcp.tool()
def general_search(
    q: str,
    type: str = "o",
    page: int = 1,
) -> Dict[str, Any]:
    """
    General search.
    """
    params = {"q": q, "type": type, "page": page}
    return _get("search", params)

@mcp.tool()
def get_resource(
    resource_name: str,
    filters: str = "{}", 
    page: int = 1
) -> Dict[str, Any]:
    """
    Generic tool to access any CourtListener API endpoint.
    """
    try:
        params = json.loads(filters)
    except json.JSONDecodeError:
        return {"error": "Invalid JSON in filters argument"}
    
    params["page"] = page
    return _get(resource_name, params)

def main():
    mcp.run()

if __name__ == "__main__":
    main()
