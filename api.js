const types = { films: "minutes", halls: "seats" };
const error = (status, message) =>
  Response.json({ error: message }, { status });

export function validate(data, field) {
  return (
    typeof data?.name === "string" &&
    data.name.trim().length > 0 &&
    data.name.length <= 100 &&
    Number.isInteger(data[field]) &&
    data[field] > 0 &&
    data[field] <= 1000 &&
    Object.keys(data).length === 2
  );
}

export default {
  async fetch(request, DB) {
    const path = new URL(request.url).pathname;
    const method = request.method;
    const match = path.match(/^\/(films|halls)(?:\/([a-f0-9-]{36}))?$/);
    if (!match) return error(404, "Путь не найден");
    const [, type, id] = match;
    const field = types[type];
    const allowed = id ? ["GET", "PUT", "DELETE"] : ["GET", "POST"];
    if (!allowed.includes(method))
      return new Response(null, {
        status: 405,
        headers: { Allow: allowed.join(", ") },
      });
    let data;
    if (method === "POST" || method === "PUT") {
      try {
        data = await request.json();
      } catch {
        return error(400, "Некорректный JSON");
      }
      if (!validate(data, field))
        return error(
          422,
          "Нужны name (1–100 символов) и " + field + " (целое от 1 до 1000)",
        );
    }
    const row = (r) => ({ id: r.id, name: r.name, [field]: r.amount });
    if (method === "GET" && !id) {
      const { rows: results } = await DB.query(
        "SELECT * FROM items WHERE category=$1 ORDER BY seq DESC LIMIT 100",
        [type],
      );
      return Response.json(results.map(row));
    }
    if (method === "POST") {
      const key = crypto.randomUUID();
      await DB.query(
        "INSERT INTO items (id,category,name,amount) VALUES ($1,$2,$3,$4)",
        [key, type, data.name.trim(), data[field]],
      );
      return Response.json(
        { id: key, name: data.name.trim(), [field]: data[field] },
        { status: 201, headers: { Location: path + "/" + key } },
      );
    }
    const missing = () => error(404, "Запись не найдена");
    if (method === "GET") {
      const item = (
        await DB.query("SELECT * FROM items WHERE category=$1 AND id=$2", [
          type,
          id,
        ])
      ).rows[0];
      return item ? Response.json(row(item)) : missing();
    }
    if (method === "DELETE") {
      const result = await DB.query(
        "DELETE FROM items WHERE category=$1 AND id=$2 RETURNING id",
        [type, id],
      );
      return result.rows.length
        ? new Response(null, { status: 204 })
        : missing();
    }
    const result = await DB.query(
      "UPDATE items SET name=$1,amount=$2 WHERE category=$3 AND id=$4 RETURNING id",
      [data.name.trim(), data[field], type, id],
    );
    return result.rows.length
      ? Response.json({ id, name: data.name.trim(), [field]: data[field] })
      : missing();
  },
};
