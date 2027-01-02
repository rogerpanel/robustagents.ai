# Deploying the landing page to robustagents.ai

A static site. Cloudflare points the domain at the Hetzner server; Caddy serves
the files over HTTPS. Nothing here serves the `rap` library or any private repo.

The pages are generated: edit `content.py` (modules), `pages.py` (home, audiences, progress) or
`m8.py` (results, demo, code), run `python site/build.py`, commit. The build also writes the browser
data and `downloads/soc-response-filter.zip` from `research/soc-response`, and the
flight pages and `downloads/flight-deadline-filter.zip` from `research/flight-deadline`.

## 1. Cloudflare DNS

In the Cloudflare dashboard for `robustagents.ai` → **DNS** → add records:

| Type | Name | Content | Proxy |
|------|------|---------|-------|
| A | `@` | `2.28.102.254` | DNS only (grey cloud) at first |
| A | `www` | `2.28.102.254` | DNS only |
| AAAA | `@` | `2a01:4f8:c012:5957::1` | DNS only |

Keep the proxy **off** until Caddy has issued a certificate (Let's Encrypt
validates over plain HTTP). You can turn the orange cloud on afterwards and set
**SSL/TLS → Full (strict)**.

## 2. Open the ports

In the Hetzner firewall attached to the server, allow inbound **TCP 80 and 443**
(in addition to SSH on 22).

## 3. Install Caddy on the server

```bash
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install -y caddy
```

## 4. Put the site in place

The site lives in the public repo, so the server can pull it with no credentials:

```bash
sudo git clone https://github.com/rogerpanel/robustagents.ai /opt/robustagents.ai
sudo git -C /opt/robustagents.ai checkout claude/kind-sagan-jrdnml   # until merged to main
sudo mkdir -p /var/www/robustagents
sudo rsync -a --delete --exclude='*.py' --exclude='*.md' --exclude=Caddyfile --exclude='__pycache__' /opt/robustagents.ai/site/ /var/www/robustagents/
```

## 5. Configure and start Caddy

```bash
sudo cp /opt/robustagents.ai/site/Caddyfile /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Visit `https://robustagents.ai`. The certificate appears within a minute.

## Updating later

```bash
sudo git -C /opt/robustagents.ai pull
sudo rsync -a --delete --exclude='*.py' --exclude='*.md' --exclude=Caddyfile --exclude='__pycache__' /opt/robustagents.ai/site/ /var/www/robustagents/
sudo cp /opt/robustagents.ai/site/Caddyfile /etc/caddy/Caddyfile && sudo systemctl reload caddy
```

`rsync` comes with Ubuntu; if it is missing: `sudo apt install -y rsync`.

## Search engines

The results, demo, code and audience pages carry `noindex`: anyone with the link can read them, search
engines do not list them. To list them, remove `listed=False` in `build.py` and the `@unlisted` lines in
the Caddyfile. The home, module and progress pages are listed.

The web root (`/var/www/robustagents`) holds only these static files. No other repository on the server
is served.
