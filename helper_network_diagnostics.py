"""Opt-in app-context TCP comparison for an already configured SSH peer."""

import hashlib
import ipaddress
import json
import socket
import subprocess
import sys


def addresses(host: str, port: int, family: str) -> list:
    try:
        values=[str(ipaddress.ip_address(host))]
    except ValueError:
        if not host or len(host)>253 or any(c in host for c in '\r\n\0'):
            raise ValueError('Invalid configured hostname')
        code=('import json,socket,sys;print(json.dumps([r[4][0] for r in '
              'socket.getaddrinfo(sys.argv[1],int(sys.argv[2]),type=socket.SOCK_STREAM)]))')
        result=subprocess.run([sys.executable,'-c',code,host,str(port)],
                              capture_output=True,text=True,timeout=1)
        if result.returncode or len(result.stdout)>16384:
            raise ValueError('Resolution unavailable')
        values=json.loads(result.stdout)
        if type(values) is not list or not 0<len(values)<=64:
            raise ValueError('Invalid resolution')
    selected={}
    for value in values:
        if type(value) is not str:raise ValueError('Invalid address')
        address=ipaddress.ip_address(value)
        if family=='inet' and address.version!=4:continue
        if family=='inet6' and address.version!=6:continue
        selected.setdefault(address.version,address)
    return list(selected.values())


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
            if len(pair)==2 and pair[0] in ('hostname','port','addressfamily'):
                if pair[0] in fields:return {'status':'invalid_ssh_config'}
                fields[pair[0]]=pair[1]
        port=int(fields['port'])
        if not 1<=port<=65535:return {'status':'invalid_ssh_config'}
        family=fields.get('addressfamily','any')
        if family not in ('any','inet','inet6'):return {'status':'invalid_ssh_config'}
        targets=addresses(fields['hostname'],port,family)
        if not targets:return {'status':'target_unavailable'}
        diagnostic={'status':'tcp_checked','checks':[],
            'ssh_config_sha256':hashlib.sha256(result.stdout.encode()).hexdigest()}
        for host in targets:
            check={'family':host.version,'target_sha256':hashlib.sha256(
                json.dumps([str(host),port]).encode()).hexdigest()}
            version=socket.AF_INET if host.version==4 else socket.AF_INET6
            with socket.socket(version,socket.SOCK_STREAM) as stream:
                stream.settimeout(.5)
                try:
                    stream.connect((str(host),port));check['connected']=True
                except OSError as error:
                    check.update(connected=False,errno=error.errno,error_type=type(error).__name__)
            diagnostic['checks'].append(check)
        diagnostic['connected']=any(row['connected'] for row in diagnostic['checks'])
        if len(targets)==1:diagnostic.update(diagnostic['checks'][0])
        return diagnostic
    except (KeyError,ValueError):
        return {'status':'target_unavailable'}
    except (OSError,subprocess.SubprocessError) as error:
        return {'status':'diagnostic_unavailable','error_type':type(error).__name__}
