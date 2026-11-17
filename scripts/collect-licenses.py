"""Generate an auditable inventory and copy upstream license notices; no network."""
from pathlib import Path
import importlib.metadata as meta, json, re, shutil, sys
root=Path(__file__).resolve().parents[1]
out=root/"apps/desktop/src-tauri/resources/licenses";out.mkdir(parents=True,exist_ok=True)
inventory=[]
for license_file in Path(sys.base_prefix).glob("*LICENSE*"):
 if license_file.is_file():shutil.copyfile(license_file,out/("Python-"+license_file.name))
def copy_files(kind,name,version,paths):
 target=out/kind/re.sub(r"[^a-zA-Z0-9_.-]","_",name+"-"+version);target.mkdir(parents=True,exist_ok=True)
 found=[]
 for i,path in enumerate(paths):
  path=Path(path)
  if path.is_file():
   dest=target/(str(i)+"-"+path.name);shutil.copyfile(path,dest);found.append(str(dest.relative_to(out)))
 return found
for dist in meta.distributions():
 name=dist.metadata["Name"];version=dist.version
 license=dist.metadata.get("License-Expression") or dist.metadata.get("License") or "; ".join(c for c in dist.metadata.get_all("Classifier",[]) if c.startswith("License"))
 if len(license)>500:license=license[:500]+" (see copied upstream full license)"
 paths=[dist.locate_file(f) for f in (dist.files or []) if any(token in str(f).upper() for token in ["LICENSE","COPYING","NOTICE"]) and ".dist-info" in str(f)]
 inventory.append(dict(ecosystem="Python",name=name,version=version,license=license,notices=copy_files("python",name,version,paths)))
lock=json.loads((root/"package-lock.json").read_text())
for key,package in lock["packages"].items():
 if not key.startswith("node_modules/") or package.get("optional"):continue
 path=root/key
 name=key.split("node_modules/")[-1]
 if not path.exists():continue
 paths=[p for p in path.iterdir() if p.is_file() and any(t in p.name.upper() for t in ["LICENSE","COPYING","NOTICE"])]
 inventory.append(dict(ecosystem="npm",name=name,version=package.get("version","unknown"),license=package.get("license","unknown"),notices=copy_files("npm",name,package.get("version","unknown"),paths)))
cargo_file=root/"artifacts/cargo-metadata.json"
if cargo_file.exists():
 for package in json.loads(cargo_file.read_text(encoding="utf-8-sig"))["packages"]:
  if not package.get("source"):continue
  path=Path(package["manifest_path"]).parent
  paths=[p for p in path.iterdir() if p.is_file() and any(t in p.name.upper() for t in ["LICENSE","COPYING","NOTICE"])]
  if package.get("license_file"):paths.append(path/package["license_file"])
  inventory.append(dict(ecosystem="Cargo",name=package["name"],version=package["version"],license=package.get("license") or "see license_file",notices=copy_files("cargo",package["name"],package["version"],paths)))
# Chromium's own distribution carries LICENSE/THIRD_PARTY_NOTICES files; retain them whole.
(root/"docs").mkdir(exist_ok=True)
(root/"docs/THIRD_PARTY_INVENTORY.json").write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding="utf-8")
(out/"inventory.json").write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding="utf-8")
lines=["# 第三方依赖与许可调查", "", "按锁文件和本机已安装依赖生成；完整原始许可位于安装资源 licenses/，Chromium许可随浏览器目录保留。该清单包含构建依赖，不代表所有条目都进入运行时。", "", "| 生态 | 名称 | 版本 | 许可声明 |", "|---|---|---|---|"]
for row in inventory:lines.append("| "+" | ".join(str(row[k] or "unknown").replace("|","/").replace("\n"," ") for k in ["ecosystem","name","version","license"])+" |")
lines += ["", "PyInstaller构建器采用GPL及其分发例外；打包应用不因此自动改为GPL。esprima为BSD，html5lib为MIT，tinycss2为BSD；以上以复制的上游许可为准。Python本体采用PSF许可，Chromium有BSD及多种第三方许可。WebView2是系统运行组件；安装器当前在缺少WebView2时下载引导安装，因此完全离线的干净系统仍需预先准备WebView2离线安装包。", "", "仓库源代码尚未选择公开分发许可证；P0没有公开发布或推送。P7须复核实际发行包与未识别许可条目。"]
(root/"docs/THIRD_PARTY_LICENSES.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
print(f"Inventoried {len(inventory)} dependency records")
