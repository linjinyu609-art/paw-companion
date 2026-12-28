// CloudBase HTTP 云函数 V2 入口。云环境缺少配置时不允许回退到单实例内存。
import cloudbase from "@cloudbase/node-sdk";
import { gameServer } from "./build_server.mjs";
import { webStore } from "./build_store.mjs";

const { TCB_ENV, CLOUDBASE_APIKEY, PAW_HOST_PIN } = process.env;
if (!TCB_ENV || !CLOUDBASE_APIKEY) throw Error("请在云函数的 API Key 设置中授权访问本环境数据库");
const app = cloudbase.init({ env: TCB_ENV, throwOnCode: true });
const server = gameServer({ store: webStore(app.database()), hosted: true, hostPin: PAW_HOST_PIN });
server.listen(9000);
