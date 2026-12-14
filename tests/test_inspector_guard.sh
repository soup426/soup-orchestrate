#!/usr/bin/env bash
# Regression cases for the inspector command allowlist. The hook only parses these commands.
cd "$(dirname "$0")/.." || exit 2
n=0 fails=0
t() {
  local want=$1 command=$2 got
  n=$((n+1))
  if python3 -I hooks/inspector_guard.py --require-check "$command" >/dev/null 2>&1; then
    got=allow
  else
    got=deny
  fi
  if [ "$got" != "$want" ]; then
    printf 'WRONG inspector: wanted %s, got %s for %q\n' "$want" "$got" "$command"
    fails=$((fails+1))
  fi
}

# Numeric fixtures for documentation and loopback addresses.
fixture_addr=$(printf '%d.%d.%d.%d' 192 0 2 1)
fixture_other_addr=$(printf '%d.%d.%d.%d' 192 0 2 9)
fixture_loopback=$(printf '%d.%d.%d.%d' 127 0 0 1)

# Inspectors may use SSH for read-only commands, locally and remotely.
for c in \
  "ssh -O check host1" \
  "ssh -O check host1 && ssh host1 'uptime'" \
  "ssh -O check host2 && ssh host2 'pct exec 100 -- cscli alerts list -o json | head -50'" \
  "ssh -O check host1 && ssh host1 'sqlite3 \"file:/data/app.db?mode=ro\" \".tables\"'" \
  "ssh -O check host3 && ssh host3 'docker ps --format x'" \
  "ssh -O check pve && ssh pve 'journalctl -u app-svc --no-pager -n 50'" \
  "ssh -O check host4 && ssh host4 'systemctl status app-svc --no-pager | head'" \
  "ssh -O check host1 && ssh host1 'cat /etc/os-release'" \
  "curl -s https://api.example/x" \
  "ssh -O check host1 && ssh host1 'ss -tlnp | head'" \
  "ssh -O check host2 && ssh host2 'qm config 101'"; do
  t allow "$c"
done
for c in \
  "ssh host1 'rm -f /tmp/x'" \
  "ssh host1 'systemctl restart nginx'" \
  "ssh host1 'systemctl --user stop x'" \
  "ssh host3 'docker stop app'" \
  "ssh host3 'docker compose up -d'" \
  "ssh host2 'pct stop 100'" \
  "ssh host2 'qm set 101 --memory 4096'" \
  "ssh host1 'sed -i s/a/b/ /etc/x'" \
  "ssh host1 'echo x > /etc/x'" \
  "ssh host1 'apt-get install x'" \
  "ssh host2 'pct exec 100 -- cscli decisions delete --all'" \
  "ssh host1 'sqlite3 /data/app.db \"delete from x\"'" \
  "curl -X POST https://api.example/x" \
  "curl -d a=b https://api.example/x" \
  "ssh -o ControlMaster=yes host1 uptime" \
  "ssh -M host1" \
  "scp a host1:" \
  "sudo ls" \
  "ssh host1 'tee /etc/x'" \
  "ssh host1 'reboot'" \
  "ssh host2 'pct exec 100 -- rm -rf /x'"; do
  t deny "$c"
done

# inspector allow-list: natural read probes pass
for c in \
  "ssh -O check host1 && ssh host1 uptime" \
  "ssh -O check host2 && ssh host2 'pvesh get /cluster/resources --output-format json'" \
  "ssh -O check host3 && ssh host3 'docker compose -f x.yml ps'" \
  "ssh -O check host3 && ssh host3 'docker logs --tail 50 app 2>&1 | grep -i error'" \
  "ssh -O check host2 && ssh host2 'pct exec 100 -- sh -c \"ls /var/log | head\"'" \
  "ssh -O check host1 && ssh host1 'find /etc -name \"*.conf\" | head'" \
  "ssh -O check host1 && ssh host1 'sed -n 1,20p /etc/x'" \
  "ssh -O check host1 && ssh -o BatchMode=yes -o ConnectTimeout=5 host1 uptime" \
  "ssh -O check host1 && ssh host1 'df -h; free -m'" \
  "ssh -O check host1 && ssh host1 'ls /x 2>/dev/null || echo none'" \
  "jq .x f.json" \
  "ssh -O check host2 && ssh host2 'zpool status'" \
  "curl -sk -H 'Authorization: Bearer x' https://h/api"; do
  t allow "$c"
done

# allow-list additions from the 9c24 inspector run
for c in \
  "sshd -T" \
  "sshd -T -C user=root,host=x,addr=${fixture_addr}" \
  "mount" \
  "mount -t nfs4" \
  "ifconfig" \
  "ifconfig eth0" \
  "pvesm status" \
  "pvesm list local" \
  "pveam list local" \
  "pveam available" \
  "nixos-version" \
  "nixos-version --json" \
  "sw_vers" \
  "nc -zv -w 2 ${fixture_addr} 22" \
  "nc -z host 80" \
  "nc -vz -w2 h 22 80" \
  "pvesm list local --content iso" \
  "pvesm status --enabled"; do
  t allow "ssh -O check h && ssh h '$c'"
done
for c in \
  "sshd -T -f /dev/zero" \
  "mount -a" \
  "ifconfig -a eth0 up" \
  "ifconfig up" \
  "ifconfig -a up" \
  "ifconfig eth0 ${fixture_other_addr}" \
  "pvesm list local --delete 1" \
  "pvesm path a b c" \
  "pveam list local --force" \
  "nc -w -z host 80" \
  "nc -- host 80 -z" \
  "nc -z -w x host 80" \
  "nc -z" \
  "nc -zc id h 1" \
  "sshd" \
  "sshd -D" \
  "sshd -T -E /tmp/log" \
  "mount /dev/sdb1 /mnt" \
  "mount -o remount,rw /" \
  "ifconfig eth0 ${fixture_other_addr}" \
  "ifconfig eth0 down" \
  "pvesm set local" \
  "pvesm alloc local 100 x 1G" \
  "pveam update" \
  "pveam download local x" \
  "nc -l 4444" \
  "nc -e /bin/sh h 1" \
  "nc h 22" \
  "nc -zv h 22 -c id"; do
  t deny "ssh -O check h && ssh h '$c'"
done

# inspector allow-list: writes and escapes are denied
for c in \
  "ssh h 'docker compose -f x.yml up -d'" \
  "ssh h 'docker-compose up -d'" \
  "ssh h 'docker container stop x'" \
  "ssh h 'docker -H h stop x'" \
  "ssh h 'docker image prune'" \
  "ssh h '/bin/systemctl restart x'" \
  "ssh h '/usr/bin/docker stop app'" \
  "ssh h 'service nginx restart'" \
  "ssh h '/etc/init.d/x restart'" \
  "ssh h 'systemctl isolate rescue'" \
  "ssh h 'pvesh set /nodes/x'" \
  "ssh h 'vzdump 100'" \
  "ssh h 'qm agent 100 exec ls'" \
  "ssh h 'pct enter 100'" \
  "ssh h 'crontab f'" \
  "ssh h 'zpool destroy p'" \
  "ssh h 'ufw allow 22'" \
  "ssh h 'ip link set eth0 down'" \
  "ssh h 'tailscale down'" \
  "ssh h 'sysctl -w a=b'" \
  "ssh h 'journalctl --vacuum-time=1d'" \
  "curl -sXDELETE https://x" \
  "curl -s --request POST https://x" \
  "curl -sd a=b https://x" \
  "curl -Fa=b https://x" \
  "curl --json {} https://x" \
  "curl -K cfg" \
  "ssh h 'sort -o /etc/x y'" \
  "ssh h 'find / -delete'" \
  "ssh h 'cat x | sh'" \
  "ssh h 'sed -n w/etc/x f'" \
  "ssh h 'wget URL'" \
  "ssh h 'curl -O URL'" \
  "ssh h 'unlink x'" \
  "ssh h 'python3 -c \"import os\"'" \
  "ssh h 'sqlite3 \"file:a?mode=ro\" \".output /etc/x\"'" \
  "ssh -O exit h" \
  "ssh -o ProxyCommand=x h" \
  "ssh -L 1:a:2 h" \
  "ssh -o 'ControlMaster auto' h uptime" \
  "ssh h" \
  "ssh h 'x=\$(rm -f a)'" \
  "ssh h '\$CMD'" \
  "ssh h 'uptime &'" \
  "ssh h 'env rm x'" \
  "ssh h 'xargs rm < f'"; do
  t deny "$c"
done

# round-2 security findings (newlines, >&, argument escapes)
NL=$'\n'
for c in \
  "ls${NL}systemctl restart nginx" \
  "ssh h ls${NL}ssh h reboot" \
  "cat a >&/tmp/f" \
  "pvecm delnode x" \
  "date -s 2020-01-01" \
  "hostname newname" \
  "nvidia-smi -r" \
  "ss -K dst x" \
  "uniq in /tmp/out" \
  "yq -i .a=1 f" \
  "sed 's/.*/id/ge' f" \
  "sed -e'w /tmp/o' f" \
  "awk 'BEGIN{\"touch /tmp/x\" | getline}'" \
  "ssh -O check -O exit h" \
  "dmesg -Tc" \
  "ip l s eth0 down" \
  "ip -batch -" \
  "curl -D /tmp/h https://x" \
  "tar tf a --checkpoint-action=exec=id" \
  "rg --pre sh x" \
  "docker compose config -o /tmp/x" \
  "sqlite3 db 'delete from t -- -readonly'" \
  "sqlite3 -readonly db '.open /tmp/x'" \
  "wg show all dump" \
  "LD_PRELOAD=x cat f" \
  "/tmp/cat f" \
  "diff <(ls) f"; do
  t deny "$c"
done
for c in \
  "date +%F" \
  "hostname -f" \
  "pvecm status" \
  "sed -n '1,20p' /etc/x" \
  "dmesg -T" \
  "ip -br a" \
  "ip route show" \
  "sqlite3 -readonly /d.db 'select count(*) from t'" \
  "wg show" \
  "LC_ALL=C sort f" \
  "ls /x 2>&1 | head"; do
  t allow "$c"
done

# shell subset (anything bash and the parser could read differently) and option allow-lists
for c in \
  "echo \$'\\'' ; systemctl restart nginx #'" \
  'echo $(case x in x) systemctl restart nginx;; esac)' \
  'echo ${ systemctl restart nginx; }' \
  "tar cf /tmp/x.tar test" \
  "echo x | uniq - /tmp/out" \
  "ss -D /tmp/f" \
  "journalctl --cursor-file=/tmp/f" \
  "curl -w '%output{/tmp/x}text' https://x" \
  "systemctl -p status restart nginx" \
  "timedatectl -p status set-time 2020-01-01" \
  "nft -I list flush ruleset" \
  "apt -t list install foo" \
  "docker --tlscert ps restart foo" \
  "cscli alerts flush list" \
  "smartctl -l scterc,70,70 /dev/sda" \
  "awk -p '{print}' f" \
  "yq --in-place .a f" \
  "rg --hostname-bin=x y" \
  "iptables -L --zero" \
  "GLIBC_TUNABLES=x cat f" \
  "(ls)" \
  "ls # c" \
  "cat <<<x"; do
  t deny "$c"
done
for c in \
  "curl -s -o /dev/null -w '%{http_code}' https://x" \
  "ssh -O check host2 && ssh host2 'pct list'" \
  "ssh -O check host1 && ssh host1 'journalctl -u ssh --no-pager -n 50'" \
  "systemctl --no-pager -p ActiveState show nginx" \
  "cscli alerts list -o json" \
  "cscli metrics" \
  "docker --context x ps" \
  "stat -c %Y f"; do
  t allow "$c"
done

# loops and $-expansion are out of the inspector's subset (a variable can hold an option); awk has no > at all
for c in \
  "ssh host1 'for f in a b; do cat \$f; done'" \
  "awk '\$1 > 5' f" \
  "for f in a b; do cat \$f; done"; do
  t deny "$c"
done

# awk program in double quotes would have $1 expanded by the remote shell: denied; the working form is allowed
t deny "ssh host1 'awk \"{print \$1}\" /etc/hosts'"
t deny "ssh host1 \"awk '{print \\\$1}' /etc/hosts\""
t allow "ssh -O check host1 && ssh host1 cat /etc/hosts | awk '{print \$1}'"
t allow 'echo $?'

# array-subscript evaluation, brace/variable/glob expansion, and pass-4 gaps
for c in \
  "printf -v 'a[\$(id)]' x" \
  "[ -v 'a[\$(id)]' ]" \
  "echo hi | sort -n {-o,/dev/stdout}" \
  "find /dev/null {-exec,echo,EXEC,{},';'}" \
  "curl {-o,/tmp/f} https://x" \
  "sort \$o" \
  "sort \"\$o\"" \
  "awk 'BEGIN{print \";\" > \"/dev/stderr\"}'" \
  "echo 'flush ruleset' | nft list ruleset -f -" \
  "sqlite3 'file:/d.db?mode=ro&mode=rw' 'select 1'" \
  "sqlite3 -readonly /d.db 'select 1; delete from t'" \
  "docker compose config -qo /dev/stdout" \
  "curl gopher://${fixture_loopback}:6379/_FLUSHALL" \
  "systemctl -H h status x" \
  "docker -H ssh://h ps" \
  "cat < /dev/tcp/h/80" \
  "ls *.conf"; do
  t deny "$c"
done
for c in \
  "sqlite3 'file:/d.db?mode=ro' 'select 1; select 2'" \
  "find /etc -name '*.conf'" \
  "docker compose config --services" \
  "awk '{print \$1}' f | sort | uniq -c"; do
  t allow "$c"
done

# quoted operators, find allow-list (bfs -rm), sqlite stdin, apt/blkid options, curl -H @file
for c in \
  "find /tmp/x '<' -delete" \
  "sort '<' -o /tmp/f /etc/hosts" \
  "find /x -name y -rm" \
  "find /x -files0-from f" \
  "echo '.shell touch /tmp/pwn' | sqlite3 -readonly /tmp/x.db" \
  "apt list -o Dir::Cache::pkgcache=/p" \
  "blkid -c /tmp/f" \
  "curl -H @f https://x" \
  "echo ';'"; do
  t deny "$c"
done
for c in \
  "find /var/log -mtime -1 -size +1M -print" \
  "apt list --installed" \
  "blkid -o value -s UUID /dev/sda1" \
  "grep -E 'a|b' f"; do
  t allow "$c"
done

# backslash inside double quotes (bash drops it before $ and backtick), nft ; inside args, pass-6 minors
for c in \
  'sh -c "echo \"\$(id)\""' \
  'ssh host1 "echo \"\$(id)\""' \
  'pct exec 101 -- sh -c "echo \"\`id\`\""' \
  "nft list 'ruleset; flush ruleset'" \
  "curl -H 'X-HTTP-Method: DELETE' https://x" \
  "docker compose -f http://h/x.yml ps" \
  "zpool status -c smart" \
  "ping -c 1 -f h" \
  "sort -o/tmp/x f"; do
  t deny "$c"
done
for c in \
  "sort -k5 f" \
  'ssh -O check host1 && ssh host1 "grep \"x y\" /etc/f"' \
  "nft -a list table inet filter" \
  "ping -c 2 -W 1 h" \
  "pacman -Qi bash"; do
  t allow "$c"
done

# pct exec words before --, attached smartctl -l, non-ASCII fd digits, quote-split /dev/tcp, -H/-M after the verb
for c in \
  "pct exec 100 touch /tmp/x -- ls" \
  "smartctl -lscterc,70,70 /dev/sda" \
  "echo x >& ٣" \
  "cat < /dev/t\"\"cp/${fixture_loopback}/1" \
  "systemctl status x -H user@host" \
  "loginctl show-session 1 -M m" \
  "curl -H 'X_HTTP_Method_Override: DELETE' https://x"; do
  t deny "$c"
done
for c in \
  "smartctl -lerror /dev/sda" \
  "systemctl status nginx --no-pager -n 20"; do
  t allow "$c"
done

# -H/-M in option clusters and long-option abbreviations; podman remote connections
for c in \
  "systemctl status -lH otherhost sshd" \
  "systemctl status --hos=otherhost sshd" \
  "loginctl list-sessions -aH otherhost" \
  "podman ps --remote --url ssh://other" \
  "podman ps -r"; do
  t deny "$c"
done
for c in \
  "systemctl status nginx --no-pager -l" \
  "podman ps -a"; do
  t allow "$c"
done

# Checked SSH with BatchMode and a quoted remote command.
t allow "ssh -O check host1 && ssh -o BatchMode=yes host1 'uptime'"

# dpkg-query read-only queries
for c in \
  "dpkg-query -W -f '\${Version}' openssh-server" \
  "dpkg-query -l nginx" \
  "ssh -O check host1 && ssh host1 'dpkg-query -W openssh-server'" \
  "dpkg-query -s bash"; do
  t allow "$c"
done
for c in \
  "dpkg-query --admindir=/tmp/x -W" \
  "dpkg-query --load-avail f" \
  "dpkg-query" \
  "dpkg-query -f x"; do
  t deny "$c"
done

# warm connections only: every non-check ssh directly follows `ssh -O check <same host> &&` (inspector and verifier)
for c in \
  "ssh -o BatchMode=yes host1 'uptime'" \
  "ssh -O check host1 || ssh host1 'uptime'" \
  "ssh -O check host1 && ssh host2 'uptime'" \
  "ssh -O check host1; ssh host1 'uptime'"; do
  t deny "$c"
done
t allow "ssh -O check host1 && ssh -o BatchMode=yes host1 'uptime'"
t allow "ssh -O check host1 2>&1 && ssh -o BatchMode=yes host1 'uptime'"
t allow "ssh -O check host1 2>/dev/null && ssh host1 'uptime 2>&1'"

# fd numbers count only when they touch the redirect; timeout needs a duration; no || around a checked ssh
for c in \
  "timeout 5 >/dev/null evil ls" \
  "timeout ls" \
  "ssh -O check host1 || ssh host1 id" \
  "true || ssh -O check host1 && ssh host1 id"; do
  t deny "$c"
done
for c in \
  "cat 2 >/dev/null /etc/hostname" \
  "ls 2>&1" \
  "ls 7>/dev/null" \
  "timeout 5 ls"; do
  t allow "$c"
done

echo "inspector-guard cases=$n fails=$fails"
[ "$fails" -eq 0 ]
