import random

def get_random_user_agent():
    """
    Gera um User-Agent aleatório, inspirado no padrão da implementação de exemplo.
    """
    chrome_versions = [f"{major}.{minor}.0.0" for major in range(100, 125) for minor in range(0, 5)]
    firefox_versions = [f"{major}.0" for major in range(90, 120)]
    safari_versions = [f"{major}.{minor}" for major in range(14, 17) for minor in range(0, 6)]
    edge_versions = [
        f"{major}.{minor}.{patch}.{build}"
        for major in range(100, 125)
        for minor in range(0, 5)
        for patch in range(1000, 1100)
        for build in range(50, 70)
    ]
    platforms = {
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
    browser_choice = random.choice(["Chrome", "Firefox", "Safari", "Edge", "Mobile"])
    print(f"[get_random_user_agent] Browser escolhido: {browser_choice}")

    if browser_choice == "Chrome":
        platform = random.choice(platforms["Windows"] + platforms["Mac"] + platforms["Linux"])
        version = random.choice(chrome_versions)
        ua = f"Mozilla/5.0 ({platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version} Safari/537.36"
    elif browser_choice == "Firefox":
        platform = random.choice(platforms["Windows"] + platforms["Mac"] + platforms["Linux"])
        version = random.choice(firefox_versions)
        ua = f"Mozilla/5.0 ({platform}; rv:{version}) Gecko/20100101 Firefox/{version}"
    elif browser_choice == "Safari":
        platform = random.choice(platforms["Mac"])
        version = random.choice(safari_versions)
        ua = f"Mozilla/5.0 ({platform}) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/{version} Safari/605.1.15"
    elif browser_choice == "Edge":
        platform = random.choice(platforms["Windows"])
        version = random.choice(edge_versions)
        ua = f"Mozilla/5.0 ({platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version.split('.')[0]}.0.0.0 Safari/537.36 Edg/{version}"
    else:  # Mobile
        platform = random.choice(platforms["Android"] + platforms["iPhone"])
        version = random.choice(chrome_versions)
        ua = f"Mozilla/5.0 ({platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version} Mobile Safari/537.36"

    print(f"[get_random_user_agent] User-Agent gerado: {ua}")
    return ua