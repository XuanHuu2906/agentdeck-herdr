# Remote Management from Mobile (iPhone / SSH)

AgentDeck's custom Liquid Glass GPUI mod runs on Herdr Desktop only and does **not** sync to mobile apps. To monitor and control sessions remotely from an iPhone or another machine:

1. Enable `systemd` linger for your user so `herdr-core` stays alive after logout (`loginctl enable-linger "$USER"`).
2. Use a private mesh VPN such as **Tailscale** rather than exposing SSH ports to the public Internet.
3. Connect over SSH from your phone and use `hc ls`, `hc attach <addr>`, `hc send <addr> "..."`, and `agentdeck status`.

AgentDeck's installer intentionally does **not** modify firewall rules, SELinux, SSH configuration, or Tailscale.
