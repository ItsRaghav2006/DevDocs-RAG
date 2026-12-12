# FastAPI pilot human review worksheet — Held-out test

Dataset version `0.2.1`. These annotations and audit flags are provisional.
For each item, choose Accept, Revise, or Reject. Record any replacement wording,
grade, or citation in Reviewer notes. See the [audit summary](pilot-benchmark-audit.md)
for severity and the review protocol.

**Judgment key**

- `body` — `docs/en/docs/tutorial/body.md`
- `deps` — `docs/en/docs/tutorial/dependencies/index.md`
- `errors` — `docs/en/docs/tutorial/handling-errors.md`
- `first` — `docs/en/docs/tutorial/first-steps.md`
- `path` — `docs/en/docs/tutorial/path-params.md`
- `query` — `docs/en/docs/tutorial/query-params.md`
- `response` — `docs/en/docs/tutorial/response-model.md`

Grades in each table are the current dataset judgments. All grades remain provisional.
Notes summarize the corrections applied. The linked excerpts preserve the pinned Markdown.

## fp031

What range of HTTP statuses does the guide associate with client errors?

**Reference answer** — The 400–499 range.

Category factual. Topic group http-errors.

**Supporting evidence**

[docs/en/docs/tutorial/handling-errors.md lines 14–14](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/handling-errors.md#L14-L14) — required

~~~text
In these cases, you would normally return an **HTTP status code** in the range of **400** (from 400 to 499).
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 3 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Errors 14 explicitly defines the 400–499 interval. The displayed en dash is valid UTF-8 in the stored reference.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp032

Should an HTTPException be returned or raised from a handler?

**Reference answer** — Raise it; it is an exception.

Category api_usage. Topic group http-errors.

**Supporting evidence**

[docs/en/docs/tutorial/handling-errors.md lines 34–34](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/handling-errors.md#L34-L34) — required

~~~text
Because it's a Python exception, you don't `return` it, you `raise` it.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 3 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Errors 34 states raise rather than return. The syntax/API category is appropriate.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp033

For the guide's missing item bar, what status and detail are returned?

**Reference answer** — HTTP 404 with JSON detail "Item not found".

Category code_understanding. Topic group http-errors.

**Supporting evidence**

[docs/en/docs/tutorial/handling-errors.md lines 54–54](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/handling-errors.md#L54-L54) — required

~~~text
But if the client requests `http://example.com/items/bar` (a non-existent `item_id` `"bar"`), that client will receive an HTTP status code of 404 (the "not found" error), and a JSON response of:
~~~

[docs/en/docs/tutorial/handling-errors.md lines 58–58](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/handling-errors.md#L58-L58) — required

~~~text
  "detail": "Item not found"
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 3 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Errors 54 and 58 give HTTP 404 and the detail text for bar. This is visible output interpretation.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp034

Why might a handler registered only for FastAPI's HTTPException miss an exception raised by Starlette internals?

**Reference answer** — A Starlette HTTPException is the base class; register the handler for Starlette's HTTPException to catch both.

Category troubleshooting. Topic group http-errors.

**Supporting evidence**

[docs/en/docs/tutorial/handling-errors.md lines 220–230](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/handling-errors.md#L220-L230) — required

~~~text
**FastAPI** has its own `HTTPException`.

And **FastAPI**'s `HTTPException` error class inherits from Starlette's `HTTPException` error class.

The only difference is that **FastAPI**'s `HTTPException` accepts any JSON-able data for the `detail` field, while Starlette's `HTTPException` only accepts strings for it.

So, you can keep raising **FastAPI**'s `HTTPException` as normally in your code.

But when you register an exception handler, you should register it for Starlette's `HTTPException`.

This way, if any part of Starlette's internal code, or a Starlette extension or plug-in, raises a Starlette `HTTPException`, your handler will be able to catch and handle it.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 3 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Errors 220–230 supplies inheritance and the reason to register Starlette's base exception handler.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp035

Which FastAPI exception should a WebSocket handler raise to close an accepted connection with a policy-violation code?

**Reference answer** — Abstain. Evidence is absent from this frozen subset.

Category unanswerable. Topic group http-errors.

**Supporting evidence**

No supporting spans. Corpus-scoped missing evidence.

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — WebSocket close exceptions and policy codes are absent. HTTPException material addresses HTTP responses, supplying no answer here.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp036

Does response_model_exclude_unset remove fields explicitly set to values equal to their defaults?

**Reference answer** — No. A field explicitly set to its default value is still included.

Category factual. Topic group advanced-response.

**Supporting evidence**

[docs/en/docs/tutorial/response-model.md lines 238–242](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L238-L242) — required

~~~text
You can set the *path operation decorator* parameter `response_model_exclude_unset=True`:

{* ../../docs_src/response_model/tutorial004_py310.py hl[22] *}

and those default values won't be included in the response, only the values actually set.
~~~

[docs/en/docs/tutorial/response-model.md lines 281–295](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L281-L295) — required

~~~text
If the data has the same values as the default ones, like the item with ID `baz`:

```Python hl_lines="3  5-6"
{
    "name": "Baz",
    "description": None,
    "price": 50.2,
    "tax": 10.5,
    "tags": []
}
```

FastAPI is smart enough (actually, Pydantic is smart enough) to realize that, even though `description`, `tax`, and `tags` have the same values as the defaults, they were set explicitly (instead of taken from the defaults).

So, they will be included in the JSON response.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 3 |

**AI-assisted review note** — Response 238–242 and 281–295 distinguish unset fields from explicitly set defaults. Development filtering questions do not disclose this distinction.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp037

How can response-model generation be disabled for a return annotation FastAPI cannot model?

**Reference answer** — Set response_model=None on the path-operation decorator.

Category api_usage. Topic group advanced-response.

**Supporting evidence**

[docs/en/docs/tutorial/response-model.md lines 216–216](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L216-L216) — required

~~~text
In this case, you can disable the response model generation by setting `response_model=None`:
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 3 |

**AI-assisted review note** — Response 216 supplies response_model=None. The annotation-disable rule is distinct from the development return-type mismatch question.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp038

A route accepts short=on as a bool and has a RedirectResponse return annotation. How is short parsed, and why can FastAPI use that annotation directly?

**Reference answer** — short becomes True. RedirectResponse is a Response subclass, so FastAPI can handle that annotation directly.

Category multi_document. Topic group advanced-response.

**Supporting evidence**

[docs/en/docs/tutorial/query-params.md lines 101–110](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L101-L110) — required

~~~text
http://127.0.0.1:8000/items/foo?short=on
```

or

```
http://127.0.0.1:8000/items/foo?short=yes
```

or any other case variation (uppercase, first letter in uppercase, etc), your function will see the parameter `short` with a `bool` value of `True`. Otherwise as `False`.
~~~

[docs/en/docs/tutorial/response-model.md lines 188–198](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L188-L198) — required

~~~text
This simple case is handled automatically by FastAPI because the return type annotation is the class (or a subclass of) `Response`.

And tools will also be happy because both `RedirectResponse` and `JSONResponse` are subclasses of `Response`, so the type annotation is correct.

### Annotate a Response Subclass { #annotate-a-response-subclass }

You can also use a subclass of `Response` in the type annotation:

{* ../../docs_src/response_model/tutorial003_03_py39.py hl[8:9] *}

This will also work because `RedirectResponse` is a subclass of `Response`, and FastAPI will automatically handle this simple case.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 2 | 2 |

**AI-assisted review note** — Query 101–110 establishes bool True for on and Response 188–198 establishes direct subclass handling. Both independent facts are required.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp039

An item endpoint should send a structured error for missing records and omit untouched defaults from successful responses. What documented options support each behavior?

**Reference answer** — Raise HTTPException with status code 404 and a JSON-serializable dictionary as detail for the missing-record error. Set response_model_exclude_unset=True on the route decorator to omit untouched defaults from successful responses.

Category multi_document. Topic group advanced-response.

**Supporting evidence**

[docs/en/docs/tutorial/handling-errors.md lines 34–40](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/handling-errors.md#L34-L40) — required

~~~text
Because it's a Python exception, you don't `return` it, you `raise` it.

This also means that if you are inside a utility function that you are calling inside of your *path operation function*, and you raise the `HTTPException` from inside of that utility function, it won't run the rest of the code in the *path operation function*, it will terminate that request right away and send the HTTP error from the `HTTPException` to the client.

The benefit of raising an exception over returning a value will be more evident in the section about Dependencies and Security.

In this example, when the client requests an item by an ID that doesn't exist, raise an exception with a status code of `404`:
~~~

[docs/en/docs/tutorial/handling-errors.md lines 64–68](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/handling-errors.md#L64-L68) — required

~~~text
When raising an `HTTPException`, you can pass any value that can be converted to JSON as the parameter `detail`, not only `str`.

You could pass a `dict`, a `list`, etc.

They are handled automatically by **FastAPI** and converted to JSON.
~~~

[docs/en/docs/tutorial/response-model.md lines 238–242](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L238-L242) — required

~~~text
You can set the *path operation decorator* parameter `response_model_exclude_unset=True`:

{* ../../docs_src/response_model/tutorial004_py310.py hl[22] *}

and those default values won't be included in the response, only the values actually set.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 2 | 0 | 0 | 0 | 2 |

**AI-assisted review note** — Errors 40 gives 404 and 64–68 gives dictionary detail. Include 404 explicitly in the answer to fully cover the missing-record case, plus Response 238–242 for untouched defaults.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp040

How do I stream a JSON response incrementally from FastAPI?

**Reference answer** — Abstain. Evidence is absent from this frozen subset.

Category unanswerable. Topic group advanced-response.

**Supporting evidence**

No supporting spans. Corpus-scoped missing evidence.

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Response directly and its subclasses are mentioned, but incremental JSON streaming procedure and framing are absent.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp041

Why should a static /users/me route be declared before /users/{user_id}?

**Reference answer** — Routes are checked in declaration order; otherwise the variable route can capture me as user_id.

Category factual. Topic group specialized-routing.

**Supporting evidence**

[docs/en/docs/tutorial/path-params.md lines 119–119](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L119-L119) — required

~~~text
Because *path operations* are evaluated in order, you need to make sure that the path for `/users/me` is declared before the one for `/users/{user_id}`:
~~~

[docs/en/docs/tutorial/path-params.md lines 123–123](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L123-L123) — required

~~~text
Otherwise, the path for `/users/{user_id}` would match also for `/users/me`, "thinking" that it's receiving a parameter `user_id` with a value of `"me"`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 3 | 0 | 0 |

**AI-assisted review note** — Path 119 and 123 explain route declaration order and the mistaken capture of me. Development path binding does not teach ordering.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp042

In the query-parameter example, what bool does short=yes produce?

**Reference answer** — True.

Category code_understanding. Topic group specialized-routing.

**Supporting evidence**

[docs/en/docs/tutorial/query-params.md lines 107–107](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L107-L107) — required

~~~text
http://127.0.0.1:8000/items/foo?short=yes
~~~

[docs/en/docs/tutorial/query-params.md lines 110–110](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L110-L110) — required

~~~text
or any other case variation (uppercase, first letter in uppercase, etc), your function will see the parameter `short` with a `bool` value of `True`. Otherwise as `False`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 3 | 0 |

**AI-assisted review note** — Query 107 and 110 explicitly support yes converting to True. It shares bool coercion with test fp038 in the same split.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp043

I want a query filter with a fixed set of string choices. Can I reuse the path guide's enum technique, and how should I define the choice type?

**Reference answer** — Yes. Query parameters can use enums the same way as path parameters. Define an Enum subclass that also inherits from str, with a fixed value for each member.

Category multi_document. Topic group specialized-routing.

**Supporting evidence**

[docs/en/docs/tutorial/path-params.md lines 133–141](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L133-L141) — required

~~~text
If you have a *path operation* that receives a *path parameter*, but you want the possible valid *path parameter* values to be predefined, you can use a standard Python <abbr title="Enumeration">`Enum`</abbr>.

### Create an `Enum` class { #create-an-enum-class }

Import `Enum` and create a sub-class that inherits from `str` and from `Enum`.

By inheriting from `str` the API docs will be able to know that the values must be of type `string` and will be able to render correctly.

Then create class attributes with fixed values, which will be the available valid values:
~~~

[docs/en/docs/tutorial/query-params.md lines 186–186](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L186-L186) — required

~~~text
You could also use `Enum`s the same way as with [Path Parameters](path-params.md#predefined-values){.internal-link target=_blank}.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 2 | 2 | 0 |

**AI-assisted review note** — Query 186 permits enum reuse. Path 133–141 explains str/Enum inheritance and fixed member values. The query page alone omits that definition.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp044

How can I configure per-client request rate limits?

**Reference answer** — Abstain. Evidence is absent from this frozen subset.

Category unanswerable. Topic group specialized-routing.

**Supporting evidence**

No supporting spans. Corpus-scoped missing evidence.

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Dependency 202 mentions monitoring, but gives no per-client rate-limit mechanism. A generic integration claim does not answer the question.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp045

How do I implement OAuth2 authorization-code flow in these examples?

**Reference answer** — Abstain. Evidence is absent from this frozen subset.

Category unanswerable. Topic group specialized-routing.

**Supporting evidence**

No supporting spans. Corpus-scoped missing evidence.

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Dependency 17 mentions authentication generically, with no OAuth2 authorization-code procedure. Absence is corpus-scoped.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp046

Why might response_model_include change runtime output without changing the full OpenAPI schema?

**Reference answer** — The include/exclude shortcut filters output, but the generated schema remains that of the complete model.

Category troubleshooting. Topic group coverage-gaps.

**Supporting evidence**

[docs/en/docs/tutorial/response-model.md lines 307–317](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L307-L317) — required

~~~text
You can also use the *path operation decorator* parameters `response_model_include` and `response_model_exclude`.

They take a `set` of `str` with the name of the attributes to include (omitting the rest) or to exclude (including the rest).

This can be used as a quick shortcut if you have only one Pydantic model and want to remove some data from the output.

/// tip

But it is still recommended to use the ideas above, using multiple classes, instead of these parameters.

This is because the JSON Schema generated in your app's OpenAPI (and the docs) will still be the one for the complete model, even if you use `response_model_include` or `response_model_exclude` to omit some attributes.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 3 |

**AI-assisted review note** — Response 307–317 supports both output filtering and the full-model schema caveat. Development covers filtering, but this task also requires the distinct schema caveat.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp047

Which documented mechanism lets several routes share an authentication requirement, and what should a helper raise to stop a request and report an HTTP error?

**Reference answer** — Use a dependency to share the authentication requirement. Raise HTTPException in the helper to stop the request and return an HTTP error.

Category multi_document. Topic group coverage-gaps.

**Supporting evidence**

[docs/en/docs/tutorial/dependencies/index.md lines 13–17](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/dependencies/index.md#L13-L17) — required

~~~text
This is very useful when you need to:

* Have shared logic (the same code logic again and again).
* Share database connections.
* Enforce security, authentication, role requirements, etc.
~~~

[docs/en/docs/tutorial/handling-errors.md lines 30–36](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/handling-errors.md#L30-L36) — required

~~~text
### Raise an `HTTPException` in your code { #raise-an-httpexception-in-your-code }

`HTTPException` is a normal Python exception with additional data relevant for APIs.

Because it's a Python exception, you don't `return` it, you `raise` it.

This also means that if you are inside a utility function that you are calling inside of your *path operation function*, and you raise the `HTTPException` from inside of that utility function, it won't run the rest of the code in the *path operation function*, it will terminate that request right away and send the HTTP error from the `HTTPException` to the client.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 2 | 2 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Dependency 13–17 supplies shared authentication and Errors 30–36 supplies raising and request termination. Some component knowledge overlaps development dependencies; the full combined answer is absent there.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp048

How do I accept a file through UploadFile in a route?

**Reference answer** — Abstain. Evidence is absent from this frozen subset.

Category unanswerable. Topic group coverage-gaps.

**Supporting evidence**

No supporting spans. Corpus-scoped missing evidence.

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Body handles Pydantic JSON, not UploadFile or multipart upload declaration. No seven-file passage supplies the requested API.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp049

What code opens and closes a SQLAlchemy session as a dependency?

**Reference answer** — Abstain. Evidence is absent from this frozen subset.

Category unanswerable. Topic group coverage-gaps.

**Supporting evidence**

No supporting spans. Corpus-scoped missing evidence.

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Dependency 16 and 191 promise or mention database use, but supply no SQLAlchemy session lifecycle code. The missing-evidence label is justified.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp050

How do I schedule a BackgroundTask after a response is sent?

**Reference answer** — Abstain. Evidence is absent from this frozen subset.

Category unanswerable. Topic group coverage-gaps.

**Supporting evidence**

No supporting spans. Corpus-scoped missing evidence.

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — No page supplies a BackgroundTask scheduling procedure. Ordinary request or dependency execution cannot establish after-response behavior.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._
