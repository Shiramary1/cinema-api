import { readFileSync } from "node:fs";
import swagger from "swagger-ui-dist";
import { join } from "node:path";

const spec = {
  openapi: "3.0.3",
  info: {
    title: "Киноафиша API",
    version: "1.0.0",
    description:
      "Сначала создайте запись через POST. Скопируйте id из ответа для GET, PUT и DELETE. Нажмите **Try it out**, затем **Execute**. Изменения сохраняются в общей базе. Удаляйте только свои записи.",
  },
  paths: {},
  components: { schemas: {} },
};
const content = (schema) => ({ "application/json": { schema } });
const ref = (name) => ({ $ref: "#/components/schemas/" + name });
for (const [path, model, tag, noun, field, example, value] of [
  ["films", "Film", "Фильмы", "фильм", "minutes", "Орбита", 110],
  ["halls", "Hall", "Кинозалы", "кинозал", "seats", "Синий зал", 80],
]) {
  const input = model + "Input";
  const id = { type: "string", format: "uuid" };
  const properties = {
    name: {
      type: "string",
      minLength: 1,
      maxLength: 100,
      pattern: "\\S",
      example,
    },
    [field]: {
      type: "integer",
      minimum: 1,
      maximum: 1000,
      example: value,
      description:
        field === "minutes" ? "Продолжительность в минутах" : "Количество мест",
    },
  };
  spec.components.schemas[input] = {
    type: "object",
    additionalProperties: false,
    properties,
    required: ["name", field],
  };
  spec.components.schemas[model] = {
    type: "object",
    properties: { id, ...properties },
    required: ["id", "name", field],
  };
  const operation = (summary, code, schema, write = false, item = false) => {
    const responses = {
      [code]: {
        description:
          code === 204 ? "Удалено" : code === 201 ? "Создано" : "Успешно",
        ...(schema ? { content: content(schema) } : {}),
      },
    };
    if (item) responses[404] = { description: "Запись не найдена" };
    if (write)
      Object.assign(responses, {
        400: { description: "Ошибка JSON" },
        413: { description: "Тело больше 8 КиБ" },
        422: { description: "Проверьте поля и значения" },
      });
    return {
      tags: [tag],
      summary,
      responses,
      ...(write
        ? { requestBody: { required: true, content: content(ref(input)) } }
        : {}),
    };
  };
  spec.paths["/" + path] = {
    get: operation("Получить список (до 100 записей)", 200, {
      type: "array",
      items: ref(model),
    }),
    post: operation("Создать " + noun, 201, ref(model), true),
  };
  spec.paths["/" + path + "/{id}"] = {
    parameters: [
      {
        name: "id",
        in: "path",
        required: true,
        schema: id,
        description: "UUID из ответа POST",
      },
    ],
    get: operation("Получить " + noun + " по ID", 200, ref(model), false, true),
    put: operation(
      "Обновить " + noun + " целиком",
      200,
      ref(model),
      true,
      true,
    ),
    delete: operation("Удалить " + noun, 204, null, false, true),
  };
}
const html = `<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Киноафиша API · Swagger UI</title><link rel="stylesheet" href="/swagger-ui.css"></head><body style="margin:0"><div id="swagger-ui"></div><script src="/swagger-ui-bundle.js"></script><script>SwaggerUIBundle({url:'/openapi.json',dom_id:'#swagger-ui',deepLinking:true,validatorUrl:null,defaultModelsExpandDepth:-1})</script></body></html>`;
const pages = new Map([
  ["/docs", ["text/html", html]],
  ["/openapi.json", ["application/json", JSON.stringify(spec)]],
]);
for (const [file, mime] of [
  ["swagger-ui.css", "text/css"],
  ["swagger-ui-bundle.js", "application/javascript"],
]) {
  pages.set("/" + file, [
    mime,
    readFileSync(join(swagger.getAbsoluteFSPath(), file)),
  ]);
}
export function docs(req, res) {
  const path = req.url.split("?")[0];
  if (
    (path === "/" || path === "/docs/") &&
    ["GET", "HEAD"].includes(req.method)
  ) {
    res.writeHead(302, { Location: "/docs" });
    res.end();
    return true;
  }
  const page = pages.get(path);
  if (!page || !["GET", "HEAD"].includes(req.method)) return false;
  res.writeHead(200, {
    "Content-Type": page[0] + "; charset=utf-8",
    "Cache-Control": "no-cache",
  });
  res.end(page[1]);
  return true;
}
