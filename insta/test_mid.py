from curl_cffi import requests
s = requests.Session(impersonate='chrome131')
r = s.get('https://www.instagram.com/', timeout=30)
text = r.text

# Check for mid in cookies
print("mid from cookies:", s.cookies.get('mid', 'NOT IN COOKIES'))

# Check for mid in HTML
patterns = ['{"mid":{"value":"', '"mid":{"value":"', '"mid":"']
for p in patterns:
    idx = text.find(p)
    if idx >= 0:
        snippet = text[idx:idx+80]
        print(f"Found pattern '{p}' -> {snippet}")
    else:
        print(f"Pattern '{p}' NOT FOUND")

# Try to get mid from session cookies
print("\nAll cookies:", dict(s.cookies))
