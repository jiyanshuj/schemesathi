"""Public government directories grouped by their advertised jurisdiction."""

DIRECTORIES = {
    "https://dbtbharat.gov.in/central-scheme/list": "Central",
    "https://msme.goa.gov.in/Home/state-government-Schemes": "Goa",
    "https://msme.goa.gov.in/home/central-ministry-schemes": "Central",
    "https://mahadbt.maharashtra.gov.in/": "Maharashtra",
    "https://mahadbt.maharashtra.gov.in/Home/Index": "Maharashtra",
    "https://dbt.bihar.gov.in/wp/DepartmentSchemeWiseReport.aspx": "Bihar",
    "https://msmesetu.bihar.gov.in/schemes/state": "Bihar",
    "https://sje.gujarat.gov.in/schemes?lang=english": "Gujarat",
    "https://cmhelpline.mp.gov.in/SchemeDashboard.aspx": "Madhya Pradesh",
    "https://scholarshipportal.mp.nic.in/": "Madhya Pradesh",
    "https://scholarshipportal.mp.nic.in/Public/OtherSchemes/GB.aspx": "Madhya Pradesh",
    "https://tribal.mp.gov.in/CMS": "Madhya Pradesh",
    "https://highereducation.mp.gov.in/": "Madhya Pradesh",
    "https://socialjustice.mp.gov.in/": "Madhya Pradesh",
    "https://ladakh.gov.in/schemes/": "Ladakh",
    "https://ladakh.nic.in/": "Ladakh",
    "https://ukrd.uk.gov.in/schemes/": "Uttarakhand",
    "https://scholarships.gov.in/All-Scholarships": "National directory",
    "https://socwelfare.py.gov.in/differently-abled-schemes": "Puducherry",
    "https://sewa.haryana.gov.in/social-security-pension-schemes/": "Haryana",
    "https://sewa.haryana.gov.in/state-schemes/": "Haryana",
    "https://dbt.bihar.gov.in/wp/SchemeList.aspx": "Bihar",
    "https://dbt.bihar.gov.in/wp/LastUpdate_Scheme.aspx": "Bihar",
    "https://gaic.gujarat.gov.in/Home/AgricultureFarmersWelfareDepartment": "Gujarat",
    "https://wcd.gujarat.gov.in/initiative": "Gujarat",
    "https://socialwelfare.uk.gov.in/services/": "Uttarakhand",
    "https://minoritywelfare.uk.gov.in/schemes-programmes/": "Uttarakhand",
    "https://sje.rajasthan.gov.in/Default.aspx?PageID=2": "Rajasthan",
    "https://sje.rajasthan.gov.in/Default.aspx?PageID=161": "Rajasthan",
    "https://adwelfare.py.gov.in/programmes-schemes": "Puducherry",
    "https://wcd.py.gov.in/women-development": "Puducherry",
}


def linked_directories(pages):
    """One bounded hop from official sites to their own public programme lists."""
    from collections import defaultdict
    import re
    from urllib.parse import urlsplit

    links = defaultdict(set)
    for url, page in sorted(pages.items()):
        host = urlsplit(url).hostname
        for title, target, tag in page.get("entries", []):
            if (tag == "a" and target and target not in pages and len(title) < 62
                    and re.search(r"(?i)\bschemes\b|yojanas\b", title)
                    and urlsplit(target).hostname == host):
                links[host].add(target)
    return {u for group in links.values() for u in sorted(group)[:10]}
