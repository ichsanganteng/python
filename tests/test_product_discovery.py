from src.products.discovery import external_product_searches, product_search_queries
from src.products.recommendation import NeedMatch

def _need(label, priority=10):
    return NeedMatch(label, "laptop", ("IT Support", "troubleshooting jaringan"), priority,
                     "Alasan", ())

def test_queries_come_from_job_needs_and_are_unique():
    result = product_search_queries([_need("Laptop", 20), _need("Laptop", 10), _need("LAN tester", 5)])
    assert result[0][0] == "Laptop"
    assert len(result) == 2
    assert "Indonesia" in result[0][1]

def test_external_search_links_are_encoded_and_three_providers():
    links = external_product_searches("LAN tester RJ45")
    assert [name for name, _ in links] == ["Google Shopping", "Tokopedia", "Shopee"]
    assert all("LAN+tester" in url for _, url in links)
