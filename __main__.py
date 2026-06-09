#!/usr/bin/python
"""
An http(s) server for jupyter callback links.
"""
import typing
import os
import inspect
import ssl
import urllib.parse
from socketserver import BaseRequestHandler, BaseServer
from http.server import HTTPServer,BaseHTTPRequestHandler

def urlencode(s):
    """
    wrapper to encode a url value
    """
    return urllib.parse.quote_plus(s)

HandlerClassType=typing.Callable[...,BaseRequestHandler]


class SecureHTTPServer(HTTPServer):
    """
    helps creating a secure connection
    """

    def __init__(self,
        server_address:typing.Tuple[str,int],
        HandlerClass:HandlerClassType,
        privateKeyFilename:typing.Optional[str]=None,
        certificateFilename:typing.Optional[str]=None):
        """ """
        HTTPServer.__init__(self,server_address,HandlerClass)
        self.privateKeyFilename=privateKeyFilename
        self.certificateFilename=certificateFilename
        self.sslContext=ssl.create_default_context()
        self.sslContext.check_hostname=False
        self.sslContext.load_cert_chain(certificateFilename,privateKeyFilename)
        self.socket=self.sslContext.wrap_socket(self.socket,server_side=True)


class StandaloneServer:
    """
    An http(s) server for jupyter callback links.
    """
    def __init__(self,
        secure:bool=True,
        port:typing.Union[None,int,str]=None,
        serverCertificateFilename:typing.Optional[str]=None):
        """ """
        self.secure:bool=secure
        self.server:typing.Optional[BaseServer]=None
        self.publicIp:typing.Optional[str]=None
        self.endpoints:typing.Dict[str,typing.Callable]={
            'openEditor':self.openEditor}
        self.port:int
        if port is None:
            if self.secure:
                self.port=443
            else:
                self.port=80
        else:
            self.port=int(port)
        if self.secure:
            if serverCertificateFilename is None:
                self.privateKeyFilename="private_key.pem"
                self.serverCertificateFilename="certificate.pem"
            else:
                self.serverCertificateFilename=serverCertificateFilename
            if not os.path.isfile(self.serverCertificateFilename):
                import subprocess
                print('*****************************************************')
                print('*** ERR: No server certificate found.  Creating... **')
                print('*****************************************************')
                cmd=[
                    'openssl','req','-new','-x509',
                    '-keyout',self.serverCertificateFilename,
                    '-out',self.serverCertificateFilename,
                    '-days','365',
                    '-nodes']
                po=subprocess.Popen(cmd,shell=True,
                    stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                out,_=po.communicate()
                print(out)
                print('********************  DONE  *************************')

    def openEditor(self,location:str,editor:typing.Optional[str]=None)->str:
        """
        Open the file in its default editor
        """
        from openEditor import openEditor
        openEditor(location,editor=editor)
        return ''

    def listParameters(self,endpoint:str)->typing.Dict[str,typing.Any]:
        """
        get a parameters listing
        """
        fn=self.endpoints[endpoint]
        argspec=inspect.getfullargspec(fn)
        ret={}
        if argspec.defaults is None:
            defaults=[]
        else:
            defaults=list(argspec.defaults)
        m=len(argspec.args)-len(defaults)
        for _ in range(m):
            defaults.insert(0,None)
        first=True
        for k,v in zip(argspec.args,defaults):
            if first:
                first=False
                if k=='self':
                    continue
            ret[k]=v
        return ret

    def getUrl(self,endpoint:str,sample:bool=False,**vargs)->str:
        """
        Given an endpoint and its args, get a url
        """
        if sample:
            vargs=self.listParameters(endpoint)
        url=[]
        if self.secure:
            url.append('https://')
        else:
            url.append('http://')
        if self.publicIp is None:
            url.append('127.0.0.1')
        else:
            url.append(self.publicIp)
        url.append(':')
        url.append(str(self.port))
        url.append('/')
        url.append(endpoint)
        first=True
        for k,v in vargs.items():
            if first:
                url.append('?')
                first=False
            else:
                url.append('&')
            url.append(urlencode(str(k)))
            if v is not None:
                url.append('=')
                url.append(urlencode(str(v)))
        return ''.join(url)

    def start(self)->None:
        """
        start the server
        """
        ip=self.publicIp
        if ip is None:
            ip='127.0.0.1'
        server_address=(ip,self.port)
        handler=self.JupyterCallbackRequestHandler
        if self.secure:
            try:
                server:HTTPServer=SecureHTTPServer(
                    server_address,handler,
                    self.privateKeyFilename,
                    self.serverCertificateFilename)
            except Exception as e:
                if str(e).find('Errno 13')>=0:
                    server_address=('',0)
                    server=SecureHTTPServer(
                        server_address,handler,
                        self.privateKeyFilename,
                        self.serverCertificateFilename)
                else:
                    raise e
        else:
            try:
                server=HTTPServer(server_address,handler)
            except Exception as e:
                if str(e).find('Errno 13')>=0:
                    server_address=('',0)
                    server=HTTPServer(server_address,handler)
                else:
                    raise e
        setattr(server,'server',self) # handy trick to get a handle back to this object # noqa: E501 # pylint: disable=line-too-long
        server_address=server.socket.getsockname()
        print(f'Started server (secure={self.secure}) on {server_address[0]}:{server_address[1]}') # noqa: E501 # pylint: disable=line-too-long
        print('Endpoints:')
        for ep in self.endpoints:
            print('  ',self.getUrl(ep,True))
        server.serve_forever()

    class JupyterCallbackRequestHandler(BaseHTTPRequestHandler):
        """
        For a list of http messages, see:
            http://www.w3.org/Protocols/rfc2616/rfc2616-sec9.html
        """
        def do_HEAD(self):
            """
            called on HTTP HEAD
            """
            if self.path in self.server._endpoints: # noqa: E501 # pylint: disable=line-too-long,protected-access
                self.send_response(200)
                self.send_header('Content-type','text/html')
                self.end_headers()
            self.send_error(404,'File not found')

        def do_PUT(self):
            """
            called on HTTP PUT
            """
            self.send_error(404,'File not found')

        def do_GET(self):
            """
            called on HTTP GET
            """
            myServer=self.server.server
            pq=self.path.split('?',1)
            while pq[0].startswith('/'):
                pq[0]=pq[0][1:]
            if pq[0] in myServer.endpoints:
                data=None
                fn=myServer.endpoints[pq[0]]
                parameters={}
                if len(pq)>1:
                    parameters=urllib.parse.parse_qs(pq[1])
                    for k,v in parameters.items():
                        if len(v)==1:
                            parameters[k]=v[0]
                data=fn(**parameters)
                if data is None:
                    data=''
                contentType='text/plain'
                if data:
                    if data[0]=='<':
                        if data.split('>',1)[0].lower().find('xml')>=0:
                            contentType='application/xml'
                        else:
                            contentType='text/html'
                    elif data[0] in ('{','['):
                        contentType='application/json'
                self.send_response(200)
                self.send_header('Content-type',contentType)
                self.send_header('Content-Length',str(len(data)))
                #self.send_header('Last-Modified',
                #   self.date_time_string(os.fstat(f.fileno()).st_mtime))
                self.end_headers()
                self.wfile.write(data.encode('utf-8'))
            else:
                self.send_error(404,f'File not found "{self.path}"')


def cmdline(args:typing.Iterable[str])->int:
    """
    Run the command line

    :param args: command line arguments (WITHOUT the filename)
    """
    _=args
    s=StandaloneServer(port="12237")
    s.start()
    return 0


if __name__=='__main__':
    import sys
    cmdline(sys.argv[1:])
