# Deployment

Not deployed yet: there is no server or domain for this platform. When there
is, it follows the pattern the sibling platforms run on:

- one small cloud VM; Caddy terminates TLS and is the only public listener;
- the API runs under systemd, bound to `127.0.0.1:8000`, as an unprivileged
  user (`robustagents-api.service` in this directory);
- secrets live in `/etc/robustagents/api.env`, never in the repository.

```bash
sudo install -m644 deploy/robustagents-api.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now robustagents-api
```
