# spine-motion

A Codex skill for authoring animal and monster Spine animations using sparse key poses and version-compatible curves.

用于制作动物与怪物 Spine 动画的 Codex 技能：分析已有骨架和动作资料，依据有限语义关键姿势与曲线生成、修改或迁移动作。

## Install / 安装

Copy the `spine-motion-authoring` folder into your Codex skills directory. The repository is named `spine-motion`; the skill folder and invocation name remain `spine-motion-authoring`.

将 `spine-motion-authoring` 整个文件夹复制到你的 Codex 技能目录，随后使用 `$spine-motion-authoring` 调用。

## Use / 使用

提供目标 skeleton JSON、匹配的 atlas 和贴图，并说明动作、时长、是否循环及位移要求。有已完成动作或 GIF 时可以同时作为参考。

示例请求：

> 使用 $spine-motion-authoring，基于这只已绑定的食人花，生成待机、特色待机、行走、奔跑、受击和普通攻击。用稀疏关键姿势体现主茎发力、根叶交替支撑与叶片延迟，输出完整 Spine JSON 和 GIF 预览。

技能禁止逐帧采样生成关键帧、固定时间步密集写键及烘焙后抽稀。已完成动作可以只读渲染为 GIF/视频像素；预览帧不能回写为动画键。

## Example / 食人花六动作案例

[案例说明与文件](examples/Corpse_Flower/README.md) · [完整 Spine JSON](examples/Corpse_Flower/skeleton_set.json) · [离线预览 HTML](examples/Corpse_Flower/preview.html)

| 待机 · idle | 特色待机 · idle_special | 行走 · walk |
|---|---|---|
| <img src="examples/Corpse_Flower/gifs/idle.gif" width="220" alt="食人花待机"> | <img src="examples/Corpse_Flower/gifs/idle_special.gif" width="220" alt="食人花特色待机"> | <img src="examples/Corpse_Flower/gifs/walk.gif" width="220" alt="食人花行走"> |
| 奔跑 · run | 受击 · hit | 普通攻击 · attack |
| <img src="examples/Corpse_Flower/gifs/run.gif" width="220" alt="食人花奔跑"> | <img src="examples/Corpse_Flower/gifs/hit.gif" width="220" alt="食人花受击"> | <img src="examples/Corpse_Flower/gifs/attack.gif" width="220" alt="食人花攻击"> |

案例包含骨架、配套图集/贴图、六份稀疏计划和检查记录。主要表现为主茎弯曲、叶片延迟与三组根叶交替支撑；案例的结构及关键姿势已核对，完整编辑器实时播放待确认。

GitHub 可直接显示上面的 GIF。交互 HTML 请下载后在本地浏览器打开。

## Files / 文件

- `spine-motion-authoring/SKILL.md`：技能入口、制作约束和工作流程。
- `spine-motion-authoring/references/`：体型迁移、稀疏计划、版本格式、GIF 参考和历史资料统计。
- `spine-motion-authoring/scripts/`：读取已有骨架/关键帧与检查新动作的辅助脚本。
- `tests/`：脚本的回归检查，使用手写的最小数据，不含原角色素材。
- `examples/Corpse_Flower/`：食人花六动作的可查看案例、资源与检查记录。

## Helpers / 辅助工具

两个辅助脚本仅依赖 Python 标准库，建议使用 Python 3.10 或更新版本；本发布副本在 Python 3.12 下检查。

在仓库根目录运行：

```bash
python -X utf8 spine-motion-authoring/scripts/inspect_spine.py "character.json" --rig
python -X utf8 spine-motion-authoring/scripts/validate_motion.py --source "original.json" --output "result.json" --animation "new_motion" --plan "motion.plan.json" --report "validation/report.json"
python -B -m unittest discover -s tests -v
python -B -X utf8 examples/Corpse_Flower/validate_example.py
```

`validate_motion.py` 的退出码 0 表示结构检查通过，1 表示错误，2 表示有需要审查的密集时间或约束问题。它不能代替匹配运行时/编辑器中的视觉、网格、接触和动作衔接检查。

## Scope / 范围

主要格式证据来自原生 Spine 4.1.24 与资料库的 3.x 转换稿。其他版本必须按其实际格式和匹配运行时核对，不能仅更改版本字符串。

历史索引记录了 21 份资料的统计、动作名和指纹，该历史资料库不随技能分发。本仓库另附食人花六动作案例，独立安装技能时只需复制 `spine-motion-authoring` 文件夹；制作其他角色仍需提供目标角色素材和可用参考。

本技能的“学习/训练”指归纳动作规则、参考案例和跨骨架迁移，没有对模型权重进行微调。GIF 观察或渲染导出所需的图像工具、Spine 编辑器/运行时须由使用环境提供。

食人花离线预览包含 Spine 官方运行时，其条款保留在案例目录的 [spine-runtime-LICENSE.txt](examples/Corpse_Flower/spine-runtime-LICENSE.txt)。
