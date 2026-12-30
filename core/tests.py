import json
import os
from unittest import skipUnless
from unittest.mock import patch, Mock
from django.test import TestCase, SimpleTestCase, Client, override_settings
from django.urls import reverse
from django.contrib.staticfiles import finders
from core.models import Role, EmployeeUser, Conversation, Message, AuditLog
from core.connectors.validator import QueryValidator, SecurityException
from core.connectors.postgres import PostgresConnector
from core.services import query


class ValidationTests(SimpleTestCase):
    allowed = {"customers", "orders"}
    def test_valid_queries(self):
        for q in [
            "SELECT * FROM customers",
            "SELECT count(*) FROM customers",
            "SELECT c.id, o.id FROM customers c JOIN orders o ON c.id=o.customer_id",
            "WITH c AS (SELECT * FROM customers) SELECT * FROM c",
            "SELECT id FROM customers UNION SELECT id FROM orders",
            "SELECT * FROM customers WHERE name LIKE '%alice%'",
            "SELECT * FROM customers WHERE id>0 AND EXISTS (SELECT 1 FROM orders WHERE orders.customer_id=customers.id)",
            "```sql\nSELECT * FROM customers\n```",
        ]:
            with self.subTest(q=q):
                safe, tables = QueryValidator.inspect(q, self.allowed)
                self.assertTrue(tables <= self.allowed)
                self.assertIn('"public"', safe)

    def test_blocked_queries(self):
        for q in [
            "", "-- comment only", ";", "DELETE FROM customers", "SELECT * FROM customers; DROP TABLE customers",
            "SELECT * FROM secrets", "SELECT * FROM other.customers", 'SELECT * FROM "Customers"',
            "SELECT * FROM pg_catalog.pg_user", "SELECT pg_sleep(10) FROM customers", "SELECT pg_catalog.count(*) FROM customers",
            "SELECT * INTO new_table FROM customers", "SELECT * FROM customers FOR UPDATE",
            "WITH x AS (DELETE FROM customers RETURNING *) SELECT * FROM x",
            "WITH x AS (SELECT * FROM secrets) SELECT * FROM x",
            "SELECT * FROM customers WHERE id IN (SELECT id FROM secrets)",
            "SELECT * FROM generate_series(1,100)",
            "SELECT * FROM customers JOIN secrets ON TRUE",
            "SELECT CAST(name AS other.customtype) FROM customers",
            "SELECT id OPERATOR(public.+) id FROM customers",
            "SELECT CAST(name AS regclass) FROM customers",
        ]:
            with self.subTest(q=q), self.assertRaises(SecurityException):
                QueryValidator.inspect(q, self.allowed)

    def test_close_unconnected(self):
        with PostgresConnector("") as c:
            c.close()
        self.assertIsNone(c.connection)


class ApplicationTests(TestCase):
    def setUp(self):
        self.user = EmployeeUser.objects.create_user(username="employee", password="test-password")
        self.other = EmployeeUser.objects.create_user(username="other", password="test-password")
        self.role = Role.objects.create(name="Sales", permissions={"allowed_tables":["customers","orders"]})
        self.user.roles.add(self.role)
        self.client.force_login(self.user)

    def post_json(self, path, data):
        return self.client.post(path, json.dumps(data), content_type="application/json")

    def fake_result(self):
        return {"generated_sql":"SELECT name FROM public.customers", "tables":["customers"], "execution_time_ms":10,
                "columns":["name"], "row_count":1, "column_count":1, "query_type":"SELECT",
                "truncated":False, "rows":[["<img src=x onerror=alert(1)>"]]}

    def fake_execute(self, user, prompt, context=None):
        audit = AuditLog.objects.create(user=user, nl_prompt=prompt, generated_sql="SELECT name FROM public.customers", execution_status="SUCCESS")
        return self.fake_result(), audit, "", 200

    def test_pages_render_and_assets_exist(self):
        for name in ("chat", "database_viewer", "settings"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "/static/core/css/base.css")
            self.assertContains(response, "/static/core/js/api.js")
        self.assertEqual(self.client.get(reverse("query_dashboard")).status_code, 302)
        for asset in ["css/base.css","css/login.css","js/api.js","js/chat.js","js/database_viewer.js","js/settings.js"]:
            self.assertTrue(finders.find("core/"+asset))

    def test_login_logout(self):
        self.client.logout()
        self.assertContains(self.client.get("/login/"), "/static/core/css/login.css")
        login = self.client.post("/login/", {"username":"employee","password":"test-password"})
        self.assertEqual(login.status_code, 302)
        self.assertEqual(self.client.post("/logout/").status_code, 302)
        self.assertEqual(self.client.get("/api/chats/").status_code, 401)

    def test_authentication_and_csrf(self):
        visitor=Client()
        for path in ["/api/chats/","/api/query-history/","/api/database/tables/","/api/profile/","/api/health/"]:
            self.assertEqual(visitor.get(path).status_code,401)
        csrf=Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(csrf.post("/api/chats/").status_code,403)
        csrf.get("/chat/")
        token=csrf.cookies["csrftoken"].value
        self.assertEqual(csrf.post("/api/chats/",HTTP_X_CSRFTOKEN=token).status_code,201)

    def test_chat_lifecycle_and_xss(self):
        with patch("core.services.query.execute",side_effect=self.fake_execute) as mock:
            created=self.client.post("/api/chats/").json()["chat"]["id"]
            response=self.post_json(f"/api/chats/{created}/messages/", {"message":"<script>alert(1)</script>"})
            self.assertEqual(response.status_code,201,response.content)
            data=response.json()
            self.assertIn("&lt;script&gt;",data["html"])
            self.assertNotIn("<img src=x onerror",data["html"])
            self.assertIn("&lt;img",data["html"])
            assistant=data["messages"][1]["id"]
            history=self.client.get(f"/api/chats/{created}/").json()
            self.assertTrue(history["messages"][1]["database_result"]["historical"])
            self.assertNotIn("onerror=alert", history["html"])
            self.assertEqual(self.post_json(f"/api/messages/{assistant}/feedback/",{"feedback":"up"}).json()["feedback"],"up")
            self.assertEqual(self.post_json(f"/api/messages/{assistant}/regenerate/",{}).status_code,201)
            self.assertEqual(self.post_json(f"/api/chats/{created}/messages/",{"message":"Now sort by name"}).status_code,201)
            self.assertTrue(mock.call_args.args[2])
            self.assertEqual(len(self.client.get("/api/chats/?q=script").json()["chats"]),1)
            self.assertEqual(self.client.delete(f"/api/chats/{created}/").status_code,200)
            self.assertFalse(Conversation.objects.filter(pk=created).exists())
            self.assertEqual(AuditLog.objects.count(),3)

    def test_cross_user_isolation_and_revocation(self):
        with patch("core.services.query.execute",side_effect=self.fake_execute):
            data=self.post_json("/api/chats/send/",{"message":"Show customers"}).json()
        cid=data["chat"]["id"]; mid=data["messages"][1]["id"]
        self.client.force_login(self.other)
        for method,path,payload in [
            ("get",f"/api/chats/{cid}/",None),("delete",f"/api/chats/{cid}/",None),
            ("post",f"/api/chats/{cid}/messages/",{"message":"Hi"}),
            ("post",f"/api/messages/{mid}/regenerate/",{}),("post",f"/api/messages/{mid}/feedback/",{"feedback":"up"})
        ]:
            result=self.post_json(path,payload) if method=="post" else getattr(self.client,method)(path)
            self.assertEqual(result.status_code,404)
        self.client.force_login(self.user); self.user.roles.clear()
        history=self.client.get(f"/api/chats/{cid}/").json()
        self.assertEqual(history["messages"][1]["status"],"restricted")
        self.assertNotIn("SELECT name",history["html"])

    def test_conversation_busy_guard(self):
        from core.services import chat
        conversation=Conversation.objects.create(user=self.user)
        token=chat.claim(conversation)
        self.assertIsNotNone(token)
        self.assertIsNone(chat.claim(conversation))
        path=f"/api/chats/{conversation.pk}/"
        self.assertEqual(self.post_json(path+"messages/",{"message":"Hi"}).status_code,409)
        self.assertEqual(self.client.delete(path).status_code,409)
        chat.release(conversation,token)
        self.assertEqual(self.client.delete(path).status_code,200)

    def test_denial_audited(self):
        self.client.force_login(self.other)
        data=self.post_json("/api/chats/send/",{"message":"Show customers"})
        self.assertEqual(data.json()["query_status"],403)
        self.assertEqual(AuditLog.objects.get().execution_status,"BLOCKED")

    def test_invalid_payloads(self):
        for value in ["",123,["x"],"x"*4001, "\x00"]:
            self.assertEqual(self.post_json("/api/execute-query/",{"user_query":value}).status_code,400)
        self.assertEqual(self.client.post("/api/execute-query/","{",content_type="application/json").status_code,400)
        self.assertEqual(self.client.get("/api/database/tables/customers/rows/?page=zero").status_code,400)
        self.assertEqual(self.client.get("/api/database/tables/customers/rows/?filters=[]").status_code,400)

    def test_database_viewer_mock(self):
        meta={"name":"customers","columns":[{"name":"name","type":"text"}],"primary_key":[]}
        with patch("core.services.query.connector") as factory:
            db=factory.return_value.__enter__.return_value
            db.list_tables.return_value=["customers"]
            db.table_metadata.return_value=meta
            db.browse.return_value=(meta,[["=SUM(1,2)"],["<script>bad</script>"]],2)
            self.assertEqual(self.client.get("/api/database/tables/").json()["tables"],[{"name":"customers"}])
            response=self.client.get("/api/database/tables/customers/rows/")
            self.assertEqual(response.status_code,200)
            self.assertIn("&lt;script&gt;",response.json()["html"])
            self.assertEqual(response.json()["total_rows"],2)
            export=self.client.get("/api/database/tables/customers/export/")
            self.assertEqual(export.status_code,200)
            self.assertIn(b"'=SUM",export.content)
            db.browse.side_effect=SecurityException("Access denied")
            self.assertEqual(self.client.get("/api/database/tables/secrets/rows/").status_code,403)


@skipUnless(os.getenv("TEST_BUSINESS_DB_URI"), "Set TEST_BUSINESS_DB_URI to a disposable seeded PostgreSQL database")
class RealPostgresTests(TestCase):
    def setUp(self):
        self.uri=os.environ["TEST_BUSINESS_DB_URI"]
        self.user=EmployeeUser.objects.create_user(username="pguser")
        self.user.roles.add(Role.objects.create(name="test",permissions={"allowed_tables":["customers","orders"]}))
        self.client.force_login(self.user)

    def test_schema_permissions_and_relationships(self):
        with PostgresConnector(self.uri) as c:
            schema=c.get_schema({"customers","orders"})
            self.assertEqual(set(schema),{"customers","orders"})
            self.assertIn("PRIMARY KEY",schema["customers"])
            self.assertIn("references customers",schema["orders"])
            self.assertNotIn("secrets",str(schema))
            with self.assertRaises(SecurityException):c.table_metadata("secrets",{"customers"})

    def test_readonly_and_positional_results(self):
        with PostgresConnector(self.uri) as c:
            columns,rows,truncated,sql,tables=c.execute_query("SELECT c.id,o.id FROM customers c JOIN orders o ON c.id=o.customer_id",{"customers","orders"})
            self.assertEqual(columns,["id","id"])
            self.assertEqual(len(rows[0]),2)
            self.assertFalse(truncated)
            c.connect()
            with c.connection.cursor() as cursor:
                cursor.execute("SHOW transaction_read_only")
                self.assertEqual(cursor.fetchone()[0],"on")
            with self.assertRaises(SecurityException):c.execute_query("SELECT * FROM secrets",{"customers"})
            with self.assertRaises(SecurityException):c.execute_query("SELECT * FROM other.customers",{"customers"})
        self.assertIsNone(c.connection)

    def test_search_sort_filter_and_bound(self):
        with PostgresConnector(self.uri) as c:
            meta,rows,total=c.browse("customers",{"customers"},search="alice")
            self.assertEqual(total,1);self.assertEqual(rows[0][1],"Alice")
            meta,rows,total=c.browse("customers",{"customers"},filters={"name":"Bob"},sort="amount",direction="desc")
            self.assertEqual(total,1)
            self.assertEqual(rows[0][1],"Bob")
            self.assertEqual(c.browse("customers",{"customers"},search="' OR 1=1 --")[2],0)
            with self.assertRaises(ValueError):c.browse("customers",{"customers"},sort="id; DELETE")
            with override_settings(QUERY_ROW_LIMIT=1):
                _,rows,truncated,_,_=c.execute_query("SELECT * FROM customers WHERE name LIKE '%a%' OR id>0",{"customers"})
                self.assertEqual(len(rows),1);self.assertTrue(truncated)

    def test_full_query_pipeline_with_mocked_ollama_http(self):
        response=Mock();response.json.return_value={"response":"SELECT name, amount FROM customers ORDER BY amount DESC"}
        with override_settings(BUSINESS_DB_URI=self.uri), patch("core.ai.orchestrator.requests.post",return_value=response) as ollama:
            result=self.client.post("/api/chats/send/",json.dumps({"message":"List customers"}),content_type="application/json")
            self.assertEqual(result.status_code,201,result.content)
            self.assertEqual(result.json()["query_status"],200,result.content)
            self.assertEqual(result.json()["messages"][1]["database_result"]["row_count"],3)
            self.assertEqual(ollama.call_args.kwargs["json"]["options"]["temperature"],0.0)
            self.assertIn("customers",ollama.call_args.kwargs["json"]["system"])
            self.assertEqual(self.client.get("/api/database/tables/customers/rows/").json()["total_rows"],3)
            self.assertEqual(self.client.get("/api/database/tables/secrets/rows/").status_code,403)

    def test_real_ollama_http_contract(self):
        """Real HTTP serialization and response handling against a local Ollama-compatible stub."""
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from threading import Thread
        captured = []

        class Stub(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"models":[{"name":"qwen2.5-coder:7b"}]}).encode())
            def do_POST(self):
                payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                captured.append((self.path,payload))
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"response":"SELECT COUNT(*) AS count FROM customers"}).encode())

        server=HTTPServer(("127.0.0.1",0),Stub)
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with override_settings(BUSINESS_DB_URI=self.uri, OLLAMA_URL=f"http://127.0.0.1:{server.server_port}",
                                   OLLAMA_MODEL="qwen2.5-coder:7b"):
                health=self.client.get("/api/health/").json()
                self.assertEqual(health["database"],"connected")
                self.assertEqual(health["ai"],"ready")
                result=self.client.post("/api/chats/send/",json.dumps({"message":"How many customers?"}),content_type="application/json")
                self.assertEqual(result.status_code,201,result.content)
                self.assertEqual(result.json()["query_status"],200,result.content)
                self.assertIn("count: 3",result.json()["messages"][1]["content"])
                self.assertEqual(captured[0][0],"/api/generate")
                self.assertEqual(captured[0][1]["stream"],False)
                self.assertIn("How many customers?",captured[0][1]["prompt"])
        finally:
            server.shutdown();server.server_close();thread.join(timeout=2)

class ApiEdgeCaseTests(TestCase):
    def setUp(self):
        user = EmployeeUser.objects.create_user(username="edge")
        user.roles.add(Role.objects.create(name="Edge", permissions={"allowed_tables": ["customers"]}))
        self.client.force_login(user)

    @override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=1024)
    def test_oversized_payload_has_413(self):
        response = self.client.post("/api/chats/send/", json.dumps({"message": "x" * 2000}),
                                    content_type="application/json")
        self.assertEqual(response.status_code, 413)
        self.assertEqual(Conversation.objects.count(), 0)

    def test_null_byte_filters_are_rejected_before_connection(self):
        with patch("core.services.query.connector") as factory:
            for params in [{"search": "bad\x00value"}, {"filters": json.dumps({"name": "bad\x00value"})}]:
                self.assertEqual(self.client.get("/api/database/tables/customers/rows/", params).status_code, 400)
            factory.assert_not_called()

    @override_settings(EXPORT_ROW_LIMIT=1)
    def test_export_detects_growth_between_count_and_fetch(self):
        with patch("core.services.query.connector") as factory:
            db = factory.return_value.__enter__.return_value
            db.browse.return_value = ({"columns": [{"name": "name"}]}, [["A"], ["B"]], 1)
            result = self.client.get("/api/database/tables/customers/export/")
            self.assertEqual(result.status_code, 400)
            self.assertNotIn("text/csv", result["Content-Type"])

class ProviderEdgeCaseTests(SimpleTestCase):
    def test_non_object_and_empty_responses(self):
        from core.ai.orchestrator import AIOrchestrator
        connector = Mock()
        connector.get_schema.return_value = {"customers": "CREATE TABLE customers (id integer)"}
        for data in [[], None, "not a response", {"response": ""}, {"response": 123}]:
            with self.subTest(data=data), patch("core.ai.orchestrator.requests.post") as post:
                post.return_value.json.return_value = data
                with self.assertRaises(RuntimeError):
                    AIOrchestrator.generate_sql("Show customers", connector, {"customers"})
