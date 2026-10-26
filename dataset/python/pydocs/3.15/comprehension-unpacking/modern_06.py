# current:
cookies = []
for domain in self._cookies.keys():
    cookies.extend(self._cookies_for_domain(domain, request))
return cookies

# proposed:
return [
    *self._cookies_for_domain(domain, request)
    for domain in self._cookies.keys()
]
