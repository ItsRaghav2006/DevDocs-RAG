# FastAPI pilot human review worksheet — Development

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

## fp001

For https://example.com/items/foo, what is the route path?

**Reference answer** — The path is the portion from the first slash after the host, such as /items/foo.

Category factual. Topic group path-basics.

**Supporting evidence**

[docs/en/docs/tutorial/first-steps.md lines 210–222](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/first-steps.md#L210-L222) — required

~~~text
"Path" here refers to the last part of the URL starting from the first `/`.

So, in a URL like:

```
https://example.com/items/foo
```

...the path would be:

```
/items/foo
```
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 3 | 0 | 0 | 0 |

**AI-assisted review note** — Span previously stopped at the opening fence. Extend through First Steps 222 to include /items/foo and the closing fence. The URL question is clear and factual.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp002

How does the value captured in a path placeholder reach the handler?

**Reference answer** — FastAPI passes the captured path value to the matching function argument.

Category factual. Topic group path-basics.

**Supporting evidence**

[docs/en/docs/tutorial/path-params.md lines 7–7](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L7-L7) — required

~~~text
The value of the path parameter `item_id` will be passed to your function as the argument `item_id`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | 0 | 0 | 0 | 3 | 1 | 0 |

**AI-assisted review note** — Body 135 independently identifies matching function parameters as path inputs, so grade 3 is warranted. Query 115–119 gives partial name-based binding support, grade 1.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp003

How can a path placeholder be declared as an integer?

**Reference answer** — Give its function parameter an int type annotation.

Category api_usage. Topic group path-basics.

**Supporting evidence**

[docs/en/docs/tutorial/path-params.md lines 17–17](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L17-L17) — required

~~~text
You can declare the type of a path parameter in the function, using standard Python type annotations:
~~~

[docs/en/docs/tutorial/path-params.md lines 21–21](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L21-L21) — required

~~~text
In this case, `item_id` is declared to be an `int`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 3 | 0 | 0 |

**AI-assisted review note** — Path 17 and 21 jointly establish the annotation and int type. This is an API declaration task.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp004

For an int item_id route, what JSON value is shown for a request to /items/3?

**Reference answer** — The response contains numeric 3 for item_id, not the string "3".

Category code_understanding. Topic group path-basics.

**Supporting evidence**

[docs/en/docs/tutorial/path-params.md lines 34–34](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L34-L34) — required

~~~text
{"item_id":3}
~~~

[docs/en/docs/tutorial/path-params.md lines 39–39](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L39-L39) — required

~~~text
Notice that the value your function received (and returned) is `3`, as a Python `int`, not a string `"3"`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 3 | 0 | 0 |

**AI-assisted review note** — Path 34 and 39 explicitly distinguish numeric 3 from a string. The visible JSON is sufficient for this behavior question.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp005

Why would /items/foo fail for an endpoint that annotates item_id as int?

**Reference answer** — FastAPI cannot parse foo as an integer and reports a path-parameter validation error.

Category troubleshooting. Topic group path-basics.

**Supporting evidence**

[docs/en/docs/tutorial/path-params.md lines 47–65](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L47-L65) — required

~~~text
But if you go to the browser at <a href="http://127.0.0.1:8000/items/foo" class="external-link" target="_blank">http://127.0.0.1:8000/items/foo</a>, you will see a nice HTTP error of:

```JSON
{
  "detail": [
    {
      "type": "int_parsing",
      "loc": [
        "path",
        "item_id"
      ],
      "msg": "Input should be a valid integer, unable to parse string as an integer",
      "input": "foo"
    }
  ]
}
```

because the path parameter `item_id` had a value of `"foo"`, which is not an `int`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 3 | 0 | 0 |

**AI-assisted review note** — Path 47–65 includes the input, parsing error, field location and explanation. The complete reference is supported.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp006

Where are query parameters located in a URL and what separates them?

**Reference answer** — They follow the question mark and are separated by ampersands.

Category factual. Topic group query-basics.

**Supporting evidence**

[docs/en/docs/tutorial/query-params.md lines 7–7](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L7-L7) — required

~~~text
The query is the set of key-value pairs that go after the `?` in a URL, separated by `&` characters.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 3 | 0 |

**AI-assisted review note** — Query 7 directly states both delimiters. The question asks URL syntax rather than parameter classification.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp007

In the Query Parameters page's pagination example, what values do skip and limit take when the URL omits both?

**Reference answer** — The example uses skip=0 and limit=10.

Category api_usage. Topic group query-basics.

**Supporting evidence**

[docs/en/docs/tutorial/query-params.md lines 35–35](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L35-L35) — required

~~~text
In the example above they have default values of `skip=0` and `limit=10`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 3 | 0 |

**AI-assisted review note** — The dependency page has a different pagination default. Name the Query Parameters page explicitly so the expected limit=10 is unambiguous.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp008

How is a query parameter made mandatory?

**Reference answer** — Declare it without a default value.

Category api_usage. Topic group query-basics.

**Supporting evidence**

[docs/en/docs/tutorial/query-params.md lines 129–129](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L129-L129) — required

~~~text
But when you want to make a query parameter required, you can just not declare any default value:
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 3 | 0 |

**AI-assisted review note** — Query 129 states the no-default rule for mandatory query parameters. Body 36 applies the rule to model attributes rather than this parameter.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp009

For the sample items URL with skip=20 and no limit, what does the handler receive?

**Reference answer** — It receives skip=20 and the default limit=10.

Category code_understanding. Topic group query-basics.

**Supporting evidence**

[docs/en/docs/tutorial/query-params.md lines 57–57](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L57-L57) — required

~~~text
* `skip=20`: because you set it in the URL
~~~

[docs/en/docs/tutorial/query-params.md lines 58–58](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L58-L58) — required

~~~text
* `limit=10`: because that was the default value
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 3 | 0 |

**AI-assisted review note** — Query 57–58 supplies both values. The sample has no dependency context, so its different pagination default is irrelevant.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp010

Why does the sample items endpoint reject a URL that omits needy?

**Reference answer** — needy is declared as a required string query parameter, so its absence causes a missing-field error.

Category troubleshooting. Topic group query-basics.

**Supporting evidence**

[docs/en/docs/tutorial/query-params.md lines 133–133](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L133-L133) — required

~~~text
Here the query parameter `needy` is a required query parameter of type `str`.
~~~

[docs/en/docs/tutorial/query-params.md lines 141–157](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/query-params.md#L141-L157) — required

~~~text
...without adding the required parameter `needy`, you will see an error like:

```JSON
{
  "detail": [
    {
      "type": "missing",
      "loc": [
        "query",
        "needy"
      ],
      "msg": "Field required",
      "input": null
    }
  ]
}
```
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 3 | 0 |

**AI-assisted review note** — The current span ends inside the JSON example. Extend through Query 157 to retain balanced JSON and fences while showing the missing-field error.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp011

What mechanism does the tutorial use to declare a structured request body?

**Reference answer** — It uses a Pydantic model as a path-operation parameter.

Category factual. Topic group request-body.

**Supporting evidence**

[docs/en/docs/tutorial/body.md lines 9–9](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/body.md#L9-L9) — required

~~~text
To declare a **request** body, you use <a href="https://docs.pydantic.dev/" class="external-link" target="_blank">Pydantic</a> models with all their power and benefits.
~~~

[docs/en/docs/tutorial/body.md lines 58–64](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/body.md#L58-L64) — required

~~~text
## Declare it as a parameter { #declare-it-as-a-parameter }

To add it to your *path operation*, declare it the same way you declared path and query parameters:

{* ../../docs_src/body/tutorial001_py310.py hl[16] *}

...and declare its type as the model you created, `Item`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Body 9 and 58–64 support both Pydantic and its handler-parameter placement. The conceptual category is reasonable.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp012

Which HTTP methods does the request-body guide suggest for sending data?

**Reference answer** — It suggests POST, PUT, DELETE, or PATCH; GET bodies are discouraged.

Category api_usage. Topic group request-body.

**Supporting evidence**

[docs/en/docs/tutorial/body.md lines 13–17](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/body.md#L13-L17) — required

~~~text
To send data, you should use one of: `POST` (the more common), `PUT`, `DELETE` or `PATCH`.

Sending a body with a `GET` request has an undefined behavior in the specifications, nevertheless, it is supported by FastAPI, only for very complex/extreme use cases.

As it is discouraged, the interactive docs with Swagger UI won't show the documentation for the body when using `GET`, and proxies in the middle might not support it.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Body 13–17 explicitly lists all four methods and discourages GET bodies. The answer tracks the guide's advice.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp013

How is a Pydantic item model added to a path-operation signature as input?

**Reference answer** — Declare a function parameter whose type is the Pydantic model.

Category api_usage. Topic group request-body.

**Supporting evidence**

[docs/en/docs/tutorial/body.md lines 58–64](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/body.md#L58-L64) — required

~~~text
## Declare it as a parameter { #declare-it-as-a-parameter }

To add it to your *path operation*, declare it the same way you declared path and query parameters:

{* ../../docs_src/body/tutorial001_py310.py hl[16] *}

...and declare its type as the model you created, `Item`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Body 58–64 explains declaring the model type on the operation parameter. Related fp011 is in the same split.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp014

Would the tutorial's JSON with name and price but no description or tax be valid?

**Reference answer** — Yes. The example treats description and tax as optional because they have defaults.

Category code_understanding. Topic group request-body.

**Supporting evidence**

[docs/en/docs/tutorial/body.md lines 49–56](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/body.md#L49-L56) — required

~~~text
...as `description` and `tax` are optional (with a default value of `None`), this JSON "`object`" would also be valid:

```JSON
{
    "name": "Foo",
    "price": 45.2
}
```
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Body 49–56 explicitly states the two fields are optional with defaults and shows the reduced valid JSON.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp015

What does FastAPI do when JSON body data fails its declared model validation?

**Reference answer** — It returns an error indicating which input was invalid.

Category troubleshooting. Topic group request-body.

**Supporting evidence**

[docs/en/docs/tutorial/body.md lines 73–73](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/body.md#L73-L73) — required

~~~text
    * If the data is invalid, it will return a nice and clear error, indicating exactly where and what was the incorrect data.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | 0 | 3 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Body 73 supports the diagnostic. Errors 188–216 independently demonstrates a failing JSON body and its field error, supporting the alternative grade 3.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp016

What does a declared response return type do to outgoing data?

**Reference answer** — FastAPI validates the output and filters it to the declared response shape.

Category factual. Topic group response-basics.

**Supporting evidence**

[docs/en/docs/tutorial/response-model.md lines 11–11](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L11-L11) — required

~~~text
* **Validate** the returned data.
~~~

[docs/en/docs/tutorial/response-model.md lines 19–19](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L19-L19) — required

~~~text
* It will **limit and filter** the output data to what is defined in the return type.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 3 |

**AI-assisted review note** — Response 11 and 19 directly supply validation and filtering. Input validation on other pages does not establish output filtering.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp017

Why can response filtering matter for confidentiality?

**Reference answer** — It removes output fields that are not declared, which can prevent extra sensitive fields from being returned.

Category factual. Topic group response-basics.

**Supporting evidence**

[docs/en/docs/tutorial/response-model.md lines 19–19](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L19-L19) — required

~~~text
* It will **limit and filter** the output data to what is defined in the return type.
~~~

[docs/en/docs/tutorial/response-model.md lines 110–110](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L110-L110) — required

~~~text
We can instead create an input model with the plaintext password and an output model without it:
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 3 |

**AI-assisted review note** — Response 19 and 110 tie the filtering rule to removal of a password field. The confidentiality claim follows from the explicit example.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp018

When is the decorator's response_model preferable to a return annotation?

**Reference answer** — Use response_model when the function actually returns a type such as a dict that differs from the declared output model.

Category api_usage. Topic group response-basics.

**Supporting evidence**

[docs/en/docs/tutorial/response-model.md lines 24–30](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L24-L30) — required

~~~text
There are some cases where you need or want to return some data that is not exactly what the type declares.

For example, you could want to **return a dictionary** or a database object, but **declare it as a Pydantic model**. This way the Pydantic model would do all the data documentation, validation, etc. for the object that you returned (e.g. a dictionary or database object).

If you added the return type annotation, tools and editors would complain with a (correct) error telling you that your function is returning a type (e.g. a dict) that is different from what you declared (e.g. a Pydantic model).

In those cases, you can use the *path operation decorator* parameter `response_model` instead of the return type.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 3 |

**AI-assisted review note** — Response 24–30 describes the return-type mismatch and decorator solution. Its scope allows the documented inheritance alternative.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp019

A handler returns a UserIn containing a password, and its decorator specifies UserOut without a password field. What happens to the password in the API response?

**Reference answer** — FastAPI filters the result to UserOut, omitting the password field.

Category code_understanding. Topic group response-basics.

**Supporting evidence**

[docs/en/docs/tutorial/response-model.md lines 110–122](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L110-L122) — required

~~~text
We can instead create an input model with the plaintext password and an output model without it:

{* ../../docs_src/response_model/tutorial003_py310.py hl[9,11,16] *}

Here, even though our *path operation function* is returning the same input user that contains the password:

{* ../../docs_src/response_model/tutorial003_py310.py hl[24] *}

...we declared the `response_model` to be our model `UserOut`, that doesn't include the password:

{* ../../docs_src/response_model/tutorial003_py310.py hl[22] *}

So, **FastAPI** will take care of filtering out all the data that is not declared in the output model (using Pydantic).
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 3 |

**AI-assisted review note** — The question makes the input/output scenario explicit. Response 110–122 explains the password exclusion without requiring included code.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp020

Why can an endpoint return a server error when its returned object lacks a declared response field?

**Reference answer** — The response fails validation, so FastAPI reports a server error rather than sending data with the wrong shape.

Category troubleshooting. Topic group response-basics.

**Supporting evidence**

[docs/en/docs/tutorial/response-model.md lines 12–12](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/response-model.md#L12-L12) — required

~~~text
    * If the data is invalid (e.g. you are missing a field), it means that *your* app code is broken, not returning what it should, and it will return a server error instead of returning incorrect data. This way you and your clients can be certain that they will receive the data and the data shape expected.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 3 |

**AI-assisted review note** — Response 12 specifically identifies missing returned fields as an application failure that yields a server error.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp021

What does dependency injection supply to a FastAPI handler?

**Reference answer** — FastAPI resolves declared requirements and supplies their results to the handler.

Category factual. Topic group dependencies.

**Supporting evidence**

[docs/en/docs/tutorial/dependencies/index.md lines 11–11](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/dependencies/index.md#L11-L11) — required

~~~text
And then, that system (in this case **FastAPI**) will take care of doing whatever is needed to provide your code with those needed dependencies ("inject" the dependencies).
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 3 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Dependency 11 directly supports resolving declared requirements. Dependency 90–94 clarifies that the injected value is the dependency result.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp022

Name a shared resource the dependency system can provide.

**Reference answer** — A database connection is one example.

Category factual. Topic group dependencies.

**Supporting evidence**

[docs/en/docs/tutorial/dependencies/index.md lines 16–16](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/dependencies/index.md#L16-L16) — required

~~~text
* Share database connections.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 3 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Dependency 16 supplies the example. Accept other documented shared resources as paraphrases during later answer grading.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp023

What should be passed to Depends for a function-based dependency?

**Reference answer** — Pass the callable itself, without calling it first.

Category api_usage. Topic group dependencies.

**Supporting evidence**

[docs/en/docs/tutorial/dependencies/index.md lines 80–80](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/dependencies/index.md#L80-L80) — required

~~~text
You **don't call it** directly (don't add the parenthesis at the end), you just pass it as a parameter to `Depends()`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 3 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Dependency 80 explicitly says to pass the callable without invoking it. No imported sample is needed.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp024

For commons: Annotated[dict, Depends(common_parameters)], where does the dependency result go?

**Reference answer** — FastAPI calls common_parameters and assigns its result to the commons parameter.

Category code_understanding. Topic group dependencies.

**Supporting evidence**

[docs/en/docs/tutorial/dependencies/index.md lines 92–94](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/dependencies/index.md#L92-L94) — required

~~~text
* Calling your dependency ("dependable") function with the correct parameters.
* Get the result from your function.
* Assign that result to the parameter in your *path operation function*.
~~~

[docs/en/docs/tutorial/dependencies/index.md lines 124–124](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/dependencies/index.md#L124-L124) — required

~~~text
commons: Annotated[dict, Depends(common_parameters)]
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 3 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — Dependency 92–94 plus visible syntax at 124 establish both calling and assignment. The variable name is part of the supplied question.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp025

Can an async handler use a normal def dependency, and how can a file route capture slashes within its file_path argument?

**Reference answer** — Yes, a normal def dependency can be used in an async handler. Use /files/{file_path:path} so file_path can match a path containing slashes.

Category multi_document. Topic group dependencies.

**Supporting evidence**

[docs/en/docs/tutorial/dependencies/index.md lines 145–151](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/dependencies/index.md#L145-L151) — required

~~~text
As dependencies will also be called by **FastAPI** (the same as your *path operation functions*), the same rules apply while defining your functions.

You can use `async def` or normal `def`.

And you can declare dependencies with `async def` inside of normal `def` *path operation functions*, or `def` dependencies inside of `async def` *path operation functions*, etc.

It doesn't matter. **FastAPI** will know what to do.
~~~

[docs/en/docs/tutorial/path-params.md lines 220–226](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L220-L226) — required

~~~text
Using an option directly from Starlette you can declare a *path parameter* containing a *path* using a URL like:

```
/files/{file_path:path}
```

In this case, the name of the parameter is `file_path`, and the last part, `:path`, tells it that the parameter should match any *path*.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 2 | 0 | 0 | 2 | 0 | 0 |

**AI-assisted review note** — Dependency 32 and 161–163 broadly cover all handler parameters and could suffice for the old synthesis. Replace with mixed async/def dependencies plus the slash-capturing route converter, requiring distinct pages.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp026

What standard describes the API schema generated by FastAPI?

**Reference answer** — FastAPI generates an OpenAPI schema.

Category factual. Topic group first-steps.

**Supporting evidence**

[docs/en/docs/tutorial/first-steps.md lines 87–87](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/first-steps.md#L87-L87) — required

~~~text
**FastAPI** generates a "schema" with all your API using the **OpenAPI** standard for defining APIs.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | 0 | 3 | 3 | 0 | 1 |

**AI-assisted review note** — First Steps 87 and Path 95 independently identify OpenAPI. Body 77, Dependency 161 and Response 13 mention integration into OpenAPI, deserving partial relevance rather than zero.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp027

Which command does the tutorial give for starting the development server?

**Reference answer** — Run fastapi dev.

Category api_usage. Topic group first-steps.

**Supporting evidence**

[docs/en/docs/tutorial/first-steps.md lines 379–379](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/first-steps.md#L379-L379) — required

~~~text
* Run the development server using the command `fastapi dev`.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 3 | 0 | 0 | 0 |

**AI-assisted review note** — First Steps 379 states fastapi dev. The question asks for the command rather than filename or production deployment.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp028

What JSON does the tutorial's root endpoint show in the browser?

**Reference answer** — It shows {"message": "Hello World"}.

Category code_understanding. Topic group first-steps.

**Supporting evidence**

[docs/en/docs/tutorial/first-steps.md lines 61–67](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/first-steps.md#L61-L67) — required

~~~text
Open your browser at <a href="http://127.0.0.1:8000" class="external-link" target="_blank">http://127.0.0.1:8000</a>.

You will see the JSON response as:

```JSON
{"message": "Hello World"}
```
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 3 | 0 | 0 | 0 |

**AI-assisted review note** — First Steps 61–67 pairs the root URL with the complete visible JSON response. The output is available despite the missing Python include.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp029

Which URL path opens the interactive page where the typed item_id parameter is shown as an integer?

**Reference answer** — Open /docs. The Path Parameters tutorial shows item_id as an integer there.

Category api_usage. Topic group first-steps.

**Supporting evidence**

[docs/en/docs/tutorial/path-params.md lines 81–89](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial/path-params.md#L81-L89) — required

~~~text
And when you open your browser at <a href="http://127.0.0.1:8000/docs" class="external-link" target="_blank">http://127.0.0.1:8000/docs</a>, you will see an automatic, interactive, API documentation like:

<img src="/img/tutorial/path-params/image01.png">

/// check

Again, just with that same Python type declaration, **FastAPI** gives you automatic, interactive documentation (integrating Swagger UI).

Notice that the path parameter is declared to be an integer.
~~~

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 1 | 3 | 0 | 0 |

**AI-assisted review note** — Path 81–89 suffices for both /docs and the integer declaration. First Steps corroborates the URL but omits the typed parameter.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._

## fp030

Which middleware class and constructor argument would allow browser requests from the single origin https://client.example?

**Reference answer** — Abstain. Evidence is absent from this frozen subset.

Category unanswerable. Topic group first-steps.

**Supporting evidence**

No supporting spans. Corpus-scoped missing evidence.

**Current document relevance judgments**

| body | deps | errors | first | path | query | response |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**AI-assisted review note** — None of the seven pages supplies CORS middleware class or origin configuration. The concrete origin avoids the earlier vague setup request.

**Human reviewer decision**

- [ ] Accept
- [ ] Revise
- [ ] Reject

**Reviewer notes**

_Human reviewer to complete._
