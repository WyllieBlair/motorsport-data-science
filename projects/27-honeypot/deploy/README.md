# Putting the honeypot on the internet

This is for later. The honeypot has never faced real attackers. These steps have not been run on a rented server, and the container has not been built. The two firewall rules were tried on a simulated network: visitors still got in, and the decoy could reach neither the outside nor its own host.

## Before you start

- **Rent a separate small server** and use it for nothing else. Never run this at home, at university or beside anything you care about. The smallest size with 1 GB of memory is enough.
- **Check the provider's rules.** Some forbid honeypots or want to be told.
- **Set a spending limit** if the provider has one.
- Assume it will be broken into one day. Keep no keys, passwords or personal files on it.

## Steps

On a new Ubuntu 24.04 server with [Docker installed](https://docs.docker.com/engine/install/ubuntu/):

1. **Move your own login away from port 22**, because the decoy needs it. Do this first, and keep your current window open until the new port works.

    ```bash
    echo "Port 22022" | sudo tee /etc/ssh/sshd_config.d/port.conf
    echo "PasswordAuthentication no" | sudo tee /etc/ssh/sshd_config.d/00-keys-only.conf
    sudo systemctl daemon-reload && sudo systemctl restart ssh.socket
    ```

    You need a working login key before you turn passwords off.

2. **In the provider's own firewall**, allow port 22022 from your address only, and ports 22 and 80 from anywhere. Don't rely on `ufw` for this, because ports opened by Docker go around it.

3. **Start the decoy.**

    ```bash
    git clone https://github.com/WyllieBlair/motorsport-data-science
    cd motorsport-data-science/projects/27-honeypot/deploy
    sudo docker compose up -d --build
    ```

4. **Stop it from reaching anything.** If someone takes over the decoy, these rules keep them from attacking others with it.

    ```bash
    sudo iptables -I DOCKER-USER -i br-honeypot -m conntrack --ctstate NEW -j DROP
    sudo iptables -I INPUT -i br-honeypot -j DROP
    ```

    They are lost when the server restarts. `sudo apt install iptables-persistent` offers to save them.

5. **Check that the block works.** This must fail:

    ```bash
    sudo docker compose exec honeypot python -c "import socket; socket.create_connection(('1.1.1.1', 443), 5)"
    ```

    If it connects, run `sudo docker compose down` and fix the rules before going further.

## Reading the log

Copy it to your own computer rather than reading it on the server:

```bash
sudo docker compose cp honeypot:/logs ./logs     # on the server
scp -P 22022 -r you@server:path/to/logs data/    # on your computer
python attacks.py data/logs                      # in projects/27-honeypot
```

- Addresses are stored as codes made with a secret key in `address.key`. Never publish that file.
- Never open or run a program from an address in the log.
- `data/` is not committed. Before publishing results, use counts, and only passwords that many addresses tried.

## Switching it off

`sudo docker compose down -v` deletes the decoy and its log. Then delete the server itself, or it keeps costing money.
