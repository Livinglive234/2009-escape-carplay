# shellcheck shell=sh
# /etc/profile.d/escapi-labwc.sh: start the compositor on tty1 (labwc's autostart then starts
# escapi-session.target). Other logins (SSH) get a normal shell.
if [ "$(tty)" = "/dev/tty1" ] && [ "$(id -un)" = "escapi" ] && [ -z "$WAYLAND_DISPLAY" ]; then
    exec labwc
fi
