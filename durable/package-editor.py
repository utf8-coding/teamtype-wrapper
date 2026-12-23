"""Package the compiled plugin and its locked runtime dependencies as a VSIX."""
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def put(name, data):
    info = ZipInfo(name)
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data, compress_type=ZIP_DEFLATED)


package = json.loads(Path('package.json').read_bytes())
package.update(publisher='local-teamtype', displayName='Teamtype (durable-v1)')
assert package['name'] == 'teamtype' and package['version'] == '0.8.2'
manifest = '''<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">
  <Metadata>
    <Identity Language="en-US" Id="teamtype" Version="0.8.2" Publisher="local-teamtype"/>
    <DisplayName>Teamtype (durable-v1)</DisplayName>
    <Description>Local build of the Teamtype collaborative editor.</Description>
    <Categories>Other</Categories>
    <Properties>
      <Property Id="Microsoft.VisualStudio.Code.Engine" Value="^1.89.0"/>
      <Property Id="Microsoft.VisualStudio.Code.ExtensionKind" Value="workspace"/>
    </Properties>
    <License>extension/LICENSE.md</License>
    <Icon>extension/images/teamtype-logo.png</Icon>
  </Metadata>
  <Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>
  <Dependencies/>
  <Assets>
    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/>
    <Asset Type="Microsoft.VisualStudio.Services.Content.License" Path="extension/LICENSE.md" Addressable="true"/>
  </Assets>
</PackageManifest>'''
types = '''<?xml version="1.0" encoding="utf-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="vsixmanifest" ContentType="text/xml"/>
  <Default Extension="json" ContentType="application/json"/>
  <Default Extension="png" ContentType="image/png"/>
  <Default Extension="js" ContentType="application/javascript"/>
  <Default Extension="md" ContentType="text/markdown"/>
  <Default Extension="txt" ContentType="text/plain"/>
</Types>'''
with ZipFile(sys.argv[1], 'w') as archive:
    put('extension.vsixmanifest', manifest)
    put('[Content_Types].xml', types)
    put('extension/package.json', json.dumps(package, indent=2))
    for name in ['out/extension.js', 'out/cursor.js', 'images/teamtype-logo.png', 'LICENSE.md']:
        put('extension/' + name, Path(name).read_bytes())
    locked = json.loads(Path('package-lock.json').read_bytes())['packages']
    for name, details in locked.items():
        if not name or details.get('dev'):
            continue
        directory = Path(name)
        assert json.loads((directory / 'package.json').read_bytes())['version'] == details['version']
        for file in sorted(directory.rglob('*')):
            if not file.is_file():
                continue
            if file.name == 'LICENSE':
                put('extension/' + str(file) + '.txt', file.read_bytes())
            elif file.suffix in {'.js', '.json', '.txt'}:
                put('extension/' + str(file), file.read_bytes())
