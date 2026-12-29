"""Opt-in app-context TCP comparison for an already configured SSH peer."""

import hashlib
import ipaddress
import json
import socket
import subprocess


def connection_check(program: str, arguments: list[str]) -> dict:
    try:
        # -G evaluates the same SSH configuration without connecting or running
        # the remote command. Never retain its potentially private output.
        result=subprocess.run([program,'-G',*arguments[:-1]],capture_output=True,
                              text=True,timeout=2)
        if result.returncode or len(result.stdout)>65536:
            return {'status':'ssh_config_unavailable'}
        fields={}
        for line in result.stdout.splitlines():
            pair=line.split(None,1)
            if len(pair)==2 and pair[0] in ('hostname','port'):
                if pair[0] in fields:return {'status':'invalid_ssh_config'}
                fields[pair[0]]=pair[1]
        host=ipaddress.ip_address(fields['hostname'])
        port=int(fields['port'])
        if not 1<=port<=65535:return {'status':'invalid_ssh_config'}
        diagnostic={'status':'tcp_checked','family':host.version,
            'target_sha256':hashlib.sha256(json.dumps([str(host),port]).encode()).hexdigest(),
            'ssh_config_sha256':hashlib.sha256(result.stdout.encode()).hexdigest()}
        family=socket.AF_INET if host.version==4 else socket.AF_INET6
        with socket.socket(family,socket.SOCK_STREAM) as stream:
            stream.settimeout(.5)
            try:
                stream.connect((str(host),port))
                diagnostic['connected']=True
            except OSError as error:
                diagnostic.update(connected=False,errno=error.errno,
                                  error_type=type(error).__name__)
        return diagnostic
    except (KeyError,ValueError):
        # Avoid unbounded DNS lookup in this bounded diagnostic. Normal SSH
        # still handles configured names; this comparison is numeric-only.
        return {'status':'numeric_target_unavailable'}
    except (OSError,subprocess.SubprocessError) as error:
        return {'status':'diagnostic_unavailable','error_type':type(error).__name__}
