"""提供公开注册、验证码和管理员开关 API。依赖应用生命周期中的账密服务、限流器与验证码存储。"""

from fastapi import Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool

from app.auth.cache import AuthCacheValue
from app.auth.registration import RegistrationDisabled, registration_enabled, set_registration
from app.auth.service import AuthenticationError
from app.config import TRIAL_LIMIT


class RegistrationInput(BaseModel):
    """校验公开注册表单，包裹密码、验证码令牌和答案，禁止调用方指定角色。"""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    username: str = Field(min_length=1, max_length=150)
    password: SecretStr = Field(min_length=8, max_length=1024)
    captcha_token: SecretStr = Field(min_length=1, max_length=128)
    captcha_answer: SecretStr = Field(min_length=1, max_length=32)


class RegistrationSettingInput(BaseModel):
    """要求显式布尔值以开启或关闭公开注册。"""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    public_registration_enabled: StrictBool


def install_registration_routes(router, require_admin, client_ip) -> None:
    """向 router 注册匿名端点与管理开关，复用管理员和客户端 IP 依赖；无返回值。"""
    @router.get("/auth/registration-status")
    def status(request: Request, response: Response) -> dict:
        """读取持久化开关供匿名客户端展示，响应禁用缓存，数据库异常向上传播。"""
        response.headers["Cache-Control"] = "no-store"
        with request.app.state.engine.connect() as connection:
            return {"public_registration_enabled": registration_enabled(connection)}

    @router.patch("/admin/settings/registration")
    def switch(request: Request, body: RegistrationSettingInput,
               actor: AuthCacheValue = Depends(require_admin)) -> dict:
        """设置并返回开关状态；权限不足或在途权限已变化返回 403，输入无效返回 422。"""
        enabled = set_registration(request.app.state.engine, actor, body.public_registration_enabled)
        if enabled is None:
            raise HTTPException(403, "需要系统管理员权限")
        return {"public_registration_enabled": enabled}

    @router.get("/auth/registration-captcha")
    def captcha(request: Request, response: Response) -> dict:
        """签发一次性验证码令牌及 SVG。开关关闭、超限或鉴权未配置时分别返回 403、429 或 503。"""
        _require_open(request, request.app.state.captcha_limiter, client_ip(request))
        response.headers["Cache-Control"] = "no-store"
        return request.app.state.registration_captcha.issue()

    @router.post("/auth/register", status_code=201, response_model=None)
    def register(request: Request, body: RegistrationInput, response: Response) -> dict | JSONResponse:
        """核销验证码并创建试用账号，成功返回角色和初始配额，失败响应不回显表单。"""
        state = request.app.state
        _require_open(request, state.registration_limiter, client_ip(request))
        if not state.registration_captcha.consume(body.captcha_token.get_secret_value(),
                                                  body.captcha_answer.get_secret_value()):
            return JSONResponse({"error_code": "CAPTCHA_INVALID"}, 422)
        try:
            user = state.auth_service.register_public(body.username.strip(), body.password.get_secret_value())
        except RegistrationDisabled:
            raise HTTPException(403, "公开注册已关闭") from None
        except AuthenticationError:
            return JSONResponse({"error_code": "REGISTRATION_INVALID"}, 422)
        response.headers["Cache-Control"] = "no-store"
        return {"role": user.role, "trial_remaining": TRIAL_LIMIT}


def _require_open(request, limiter, ip):
    with request.app.state.engine.connect() as connection:
        if not registration_enabled(connection):
            raise HTTPException(403, "公开注册已关闭")
    if request.app.state.auth_service is None:
        raise HTTPException(503, "鉴权服务尚未配置")
    if not limiter.allow(f"ip:{ip}"):
        raise HTTPException(429, "注册请求过于频繁")
