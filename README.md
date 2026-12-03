# cc-dyefast-lab · 色牢度染厂台

其他垂类 · 纺织印染色牢度与出厂色卡。

- 后端：Falcon + Waitress + SQLite  
- 前端：多 HTML 真翻页 + 织机双栏靛蓝  
- 端口：**13400**  
- 账号：`dispatcher` / `dyefast`（写）或 `observer` / `dyefast`（只读）

## 主链八页（避开坞检/冷链/矿样/窑火同骨）

坯布入厂 → 染液配方 → 轧染开车 → 皂洗牢度 → 摩擦牢度 → 日晒牢度 → 色差判级 → 出厂色卡

## 封锁样闸（DF-F09）

色差档为 **退染** 的批次不得封出厂色卡；已封样不得回刷；同批封样不得双写。

- 写口：`POST /api/cards/{id}/status {"status":"已封样"}` —— 单事务 `BEGIN IMMEDIATE`
  内校验色差档与同批唯一性，退染/回刷/双写一律 400。
- 正式封样簿：`GET /api/cards/sealed` —— 只收已封样且色差档非退染，退染影子行剔除。
- 仓管屏：`GET /api/dye/warehouse[?lot=...]` —— 齐套灯逐批给可否封样与拒因，
  退染档恒为不可封；`view` 聚合拒因、判级详情与是否已封样。

工程形态取「A：封样闸锁进色卡写口 + 封样簿改读正式集合（退染外）」，
不使用影子旁路两轨双写。

## 本地

```powershell
cd claude-workspace\scripts
python _smoke_lab_access.py --dir ..\cc-dyefast-lab --keep-up
# http://127.0.0.1:13400/login
```
