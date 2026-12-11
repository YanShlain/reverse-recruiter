def company_key(company: str) -> str:
    """Identity of a company for exclusions: case and surrounding spaces do not matter."""
    return company.strip().lower()
