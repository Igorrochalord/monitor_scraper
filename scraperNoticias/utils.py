# utils.py
import random

def get_platforms():
    return {
        "Windows": [
            "Windows NT 10.0; Win64; x64",
            "Windows NT 10.0; Win64",
            "Windows NT 10.0"
        ],
        "Mac": [
            "Macintosh; Intel Mac OS X 10_15_7",
            "Macintosh; Intel Mac OS X 11_6_5",
            "Macintosh; Intel Mac OS X 12_4",
            "Macintosh; Intel Mac OS X 13_3"
        ],
        "Linux": [
            "X11; Linux x86_64",
            "X11; Ubuntu; Linux x86_64",
            "X11; Fedora; Linux x86_64"
        ],
        "Android": [
            "Linux; Android 13; SM-G998B",
            "Linux; Android 12; Pixel 6 Pro",
            "Linux; Android 11; OnePlus 8T",
            "Linux; Android 10; Mi 10"
        ],
        "iPhone": [
            "iPhone; CPU iPhone OS 16_6_1 like Mac OS X",
            "iPhone; CPU iPhone OS 15_4_1 like Mac OS X"
        ]
    }

def get_browser_versions():
    chrome_versions = [f"{major}.{minor}.0.0" for major in range(100, 125) for minor in range(0, 5)]
    firefox_versions = [f"{major}.0" for major in range(90, 120)]
    safari_versions = [f"{major}.{minor}" for major in range(14, 17) for minor in range(0, 6)]
    edge_versions = [f"{major}.{minor}.{patch}.{build}" for major in range(100, 125) for minor in range(0, 5) 
                     for patch in range(1000, 1100) for build in range(50, 70)]
    
    return {
        "chrome_versions": chrome_versions,
        "firefox_versions": firefox_versions,
        "safari_versions": safari_versions,
        "edge_versions": edge_versions
    }

def generate_random_user_agent():
    platforms = get_platforms()
    versions = get_browser_versions()
    
    browser_choice = random.choice(["Chrome", "Firefox", "Safari", "Edge", "Mobile"])
    
    if browser_choice == "Chrome":
        platform = random.choice(platforms["Windows"] + platforms["Mac"] + platforms["Linux"])
        version = random.choice(versions["chrome_versions"])
        return f"Mozilla/5.0 ({platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version} Safari/537.36"

    elif browser_choice == "Firefox":
        platform = random.choice(platforms["Windows"] + platforms["Mac"] + platforms["Linux"])
        version = random.choice(versions["firefox_versions"])
        return f"Mozilla/5.0 ({platform}; rv:{version}) Gecko/20100101 Firefox/{version}"

    elif browser_choice == "Safari":
        platform = random.choice(platforms["Mac"])
        version = random.choice(versions["safari_versions"])
        return f"Mozilla/5.0 ({platform}) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/{version} Safari/605.1.15"

    elif browser_choice == "Edge":
        platform = random.choice(platforms["Windows"])
        version = random.choice(versions["edge_versions"])
        return f"Mozilla/5.0 ({platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version.split('.')[0]}.0.0.0 Safari/537.36 Edg/{version}"

    elif browser_choice == "Mobile":
        platform = random.choice(platforms["Android"] + platforms["iPhone"])
        version = random.choice(versions["chrome_versions"])
        return f"Mozilla/5.0 ({platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version} Mobile Safari/537.36"