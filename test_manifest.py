from package_manifest import manifest
status='''Package: python3
Status: install ok installed
Version: 3.13
Architecture: amd64

Package: storcli
Status: install ok installed
Version: 7.0
Architecture: amd64

Package: libc6
Status: install ok installed
Version: 2.41
Architecture: amd64

Package: removed
Status: deinstall ok config-files
Architecture: amd64
'''
m=manifest(status,'python3','', ['storcli'],'amd64',True)
assert len(m['installed'])==3 and len(m['requested'])==2
try: manifest(status,'python3 ipmitool','',['storcli'],'amd64',True)
except ValueError as e: assert 'ipmitool' in str(e)
else: raise AssertionError('Missing required package allowed')
print('PASS: installed packages, categories, required-package verification')
