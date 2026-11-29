# 接口状态码

> 统一响应：`code` 直接使用 HTTP 状态码，成功统一为 200，失败原因看 `message`。
> 前端建议：`code === 200` 视为成功，否则提示 `message`。
> 新增状态码时请同步本文档。

## 成功

| code | message | 场景 |
| --- | --- | --- |
| 200 | 注册成功 / 登录成功 / 刷新成功 / 已退出登录 / ok | 所有成功请求 |

## 客户端错误

| code | message | 场景 |
| --- | --- | --- |
| 400 | 请求格式错误 | JSON 解析失败 |
| 401 | 手机号或密码错误 | 密码登录失败 |
| 401 | 缺少 Bearer Token | 未携带 Authorization |
| 401 | Token 无效 | 签名错误、格式错误 |
| 401 | Token 已过期 | access token 过期 |
| 401 | Token 类型不正确 | 用 refresh token 调业务接口 |
| 401 | Token 内容不合法 | payload 缺少或错误 sub |
| 401 | 用户不存在或已停用 | 账号被禁用或已删除 |
| 401 | refresh token 无效或已过期 | 刷新重放、已登出 |
| 403 | 无权访问该会话 | 访问他人会话 |
| 404 | 会话不存在 | thread_id 不存在 |
| 404 | Not Found | 路由或资源不存在 |
| 405 | Method Not Allowed | 请求方法不支持 |
| 409 | 该手机号已注册 | 注册时手机号重复 |
| 409 | 该邮箱已被使用 | 注册时邮箱重复 |
| 413 | 文件不能超过 20 MB | 上传文件超过大小限制 |
| 415 | 仅支持 jpg / png / webp 图片和 mp4 视频 | 上传不支持的文件类型 |
| 422 | 请求参数校验失败 | 字段缺失/格式错误，`data` 为字段级错误数组 |
| 422 | 附件不可用 | attachments 不是有效的 /media 地址或文件已不存在 |
| 429 | 请求过于频繁 | 限流（预留） |

## 服务端错误

| code | message | 场景 |
| --- | --- | --- |
| 500 | 服务器内部错误 | 未捕获异常 |
| 502 | 第三方服务异常 | 短信网关 / LLM 上游失败（预留） |
| 503 | 服务暂不可用 | 维护中或依赖不可用（预留） |


## 请求示例

```bash
# 注册
curl -X POST http://127.0.0.1:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"phone":"13800138000","password":"supersecret123","nickname":"张三"}'

# 登录
curl -X POST http://127.0.0.1:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"phone":"13800138000","password":"supersecret123"}'

# 带登录态访问
curl http://127.0.0.1:8000/api/users/me \
  -H "Authorization: Bearer <access_token>"

# 上传图片/视频（jpg/png/webp/mp4，≤20MB），返回的 url 用于聊天附件
curl -X POST http://127.0.0.1:8000/api/files \
  -H "Authorization: Bearer <access_token>" \
  -F "file=@broccoli.png"

# 对话：不传 thread_id 自动新建会话；传附件时按上传接口返回的 url 回填
curl -X POST http://127.0.0.1:8000/api/chat \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{"message":"这个食材怎么吃？","attachments":["/media/2026-11-28/xxx.png"]}'

# 新建空会话
curl -X POST http://127.0.0.1:8000/api/threads \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{"title":"控糖饮食"}'

# 会话列表 / 详情 / 删除
curl "http://127.0.0.1:8000/api/threads?limit=20&offset=0" -H "Authorization: Bearer <access_token>"
curl http://127.0.0.1:8000/api/threads/<thread_id> -H "Authorization: Bearer <access_token>"
curl -X DELETE http://127.0.0.1:8000/api/threads/<thread_id> -H "Authorization: Bearer <access_token>"
```

## 会话与附件说明

- `POST /api/threads` 新建空会话；`GET /api/threads/{id}` 返回会话信息与全部消息（含附件元数据）。
- `DELETE /api/threads/{id}` 删除会话及其全部消息。
- 继续历史对话：调用 `/api/chat` 时带上同一个 `thread_id`。
- 附件先调 `POST /api/files`，再把返回的 `url` 放进 `attachments`；图片会交给视觉模型，视频本期只存储不解析。
- 历史消息全部落库；超出上下文阈值时自动把较早消息压缩为摘要，接口仍返回完整历史。

## 成功响应

```json
{
  "code": 200,
  "message": "注册成功",
  "data": {
    "id": 1,
    "phone": "13800138000",
    "email": null,
    "nickname": "张三",
    "is_active": true,
    "created_at": "2026-11-28T12:25:55"
  },
  "request_id": "8718f2a5e7394488906a997170df75df",
  "timestamp": "2026-11-28T12:25:55Z"
}
```

## 失败响应

```json
{
  "code": 401,
  "message": "手机号或密码错误",
  "data": null,
  "request_id": "8718f2a5e7394488906a997170df75df",
  "timestamp": "2026-11-28T12:25:55Z"
}
```

## 追加说明

- `request_id` 同时写在响应头 `X-Request-ID`，客户端可传同名请求头做链路串联。
- `timestamp` 为 UTC ISO8601，精确到秒。
- `/healthz` 为运维探活接口，不套统一包裹。
- SSE 流式接口 `/api/chat/stream` 返回 `text/event-stream`，不走统一包裹；建立流之前的错误按统一格式返回。
- 客户端主动断开 SSE 连接即停止生成；已经生成的部分会保存为 assistant 消息，下次打开会话仍能看到。
