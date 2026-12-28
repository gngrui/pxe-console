import tempfile
from pathlib import Path
from compiler import (driver_defaults, linkdata_option, validate_config, boot_policy,
                      comparison, parse_config)

class Tree:
    def git(self, op, path, check):
        return b'obj-$(CONFIG_SCSI_TEST_RAID) += ps3stor.o' if path.endswith('/linkdata/ps3stor/Makefile') else b''

raid = linkdata_option(Tree(), 'baseline')
assert raid == 'SCSI_TEST_RAID'
base = 'CONFIG_X86_64=y\n# CONFIG_NGBE is not set\nCONFIG_MLX5_CORE=y\n'
seed = driver_defaults(base, raid)
validate_config(seed)
assert driver_defaults(seed, raid) == seed
assert parse_config(seed)['CONFIG_MLX5_CORE'] == 'y'
assert 'CONFIG_NGBE=m' in seed and 'CONFIG_TXGBE=m' in seed
assert 'CONFIG_SCSI_TEST_RAID' not in driver_defaults(base,'')
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root/'raid.symbol').write_text(raid)
    chosen = seed.replace('CONFIG_MLX4_EN=m','# CONFIG_MLX4_EN is not set')
    for name, text in [('baseline',base),('input',chosen),('final',chosen)]:
        (root/(name+'.config')).write_text(text)
    assert comparison(root)['rows']
    policy = boot_policy(root,None)
    assert 'ps3stor force' in policy and 'mlx5_core' not in policy and 'mlx4_en' not in policy
    assert 'ngbe auto' in boot_policy(root,[])
    try: boot_policy(root,['mlx4_en'])
    except ValueError: pass
    else: raise AssertionError
try: validate_config(seed+'CONFIG_NGBE=y\n')
except ValueError: pass
else: raise AssertionError
print('PASS config, defaults, snapshot comparison and boot policy')
