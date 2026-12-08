# Canvas Module XML Reference

Every tag that can appear in a Canvas export's `course_settings/module_meta.xml`, plus the module-related parts of `imsmanifest.xml`.

Checked on 2026-12-06 against the Canvas LMS source code:

- Exporter (writes `module_meta.xml`): [`lib/cc/module_meta.rb`](https://github.com/instructure/canvas-lms/blob/master/lib/cc/module_meta.rb)
- Importer (reads it back in): [`app/models/importers/context_module_importer.rb`](https://github.com/instructure/canvas-lms/blob/master/app/models/importers/context_module_importer.rb)
- Module model (valid values): [`app/models/context_module.rb`](https://github.com/instructure/canvas-lms/blob/master/app/models/context_module.rb)
- Field meanings, from the API side: [Canvas Modules API](https://canvas.instructure.com/doc/api/modules.html)
- Schema linked from the file header: `https://canvas.instructure.com/xsd/cccv1p0.xsd`

"Seen" = appears in the public template exports used during development.

---

## `module_meta.xml`

### Root

```
<modules>                      wrapper around every module
```

### `<module identifier="...">`

| Tag | Always there? | Values | Seen |
|---|---|---|---|
| `title` | Yes | text | ✅ |
| `workflow_state` | Yes | `active`, `unpublished` (`deleted` modules aren't exported) | ✅ |
| `position` | Yes | 1, 2, 3… | ✅ |
| `locked` | Yes | `true` / `false` | ✅ |
| `require_sequential_progress` | If set | `true` / `false` | ✅ |
| `unlock_at` | If set | date/time the module unlocks | |
| `requirement_count` | If set | number; controls "complete all" vs "complete one" | |
| `prerequisites` | If any | list of `<prerequisite>` (below) | |
| `items` | Yes | list of `<item>` (below) | ✅ |
| `completionRequirements` | If any | list of `<completionRequirement>` (below) | |

### `<prerequisite type="context_module">`

A module that must be completed before this one. `type` is always `context_module`.

| Tag | Values |
|---|---|
| `title` | the other module's title |
| `identifierref` | the other **module's** `identifier` |

### `<completionRequirement type="...">`

What a student must do with an item to complete the module.

| Tag | Always there? | Values |
|---|---|---|
| `identifierref` | Yes | the **item's** `identifier` |
| `min_score` | If set | number (only for `min_score`) |
| `min_percentage` | If set | number (only for `min_percentage`) |

Valid `type` values: `must_view`, `must_mark_done`, `must_contribute`, `must_submit`, `min_score`, `min_percentage`.

### `<item identifier="...">`

| Tag | Always there? | Values | Seen |
|---|---|---|---|
| `content_type` | Yes | see table below | ✅ |
| `workflow_state` | Yes | `active`, `unpublished` | ✅ |
| `title` | Yes | text | ✅ |
| `position` | Yes | 1, 2, 3… within the module | ✅ |
| `new_tab` | Yes | `true` / `false` / empty (`<new_tab/>`) | ✅ |
| `indent` | Yes | 0, 1, 2… | ✅ |
| `link_settings_json` | Yes, in current Canvas | JSON text (link display settings) | ❌ missing in older exports, treat as optional |
| `identifierref` | Not on sub-headers | resource id in `imsmanifest.xml` | ✅ |
| `url` | External URLs / tools only | web address | |
| `global_identifierref` | External tools from another course only | id | |
| `lti_resource_link_lookup_uuid` | Some external tools only | id | |

### `content_type` values

| Value | On the Modules page | Seen |
|---|---|---|
| `WikiPage` | Page | ✅ |
| `Attachment` | File | ✅ |
| `Quizzes::Quiz` | Quiz (Classic, and sometimes New Quizzes) | ✅ |
| `ContextModuleSubHeader` | Text header | ✅ |
| `Assignment` | Assignment (and often New Quizzes) | |
| `DiscussionTopic` | Discussion | |
| `ExternalUrl` | External link | |
| `ContextExternalTool` | External tool / LTI (Kaltura, etc.) | |

---

## `imsmanifest.xml` (module-related parts only)

### `<organizations>`: the module tree, titles only

```
<organizations>
  <organization identifier="org_1" structure="rooted-hierarchy">
    <item identifier="LearningModules">          ← fixed wrapper, always this id
      <item identifier="(module id)">            ← one per module
        <title>
        <item identifier="(item id)" identifierref="(resource id)">   ← one per item
          <title>                                ← no identifierref on sub-headers
```

### `<resources>`: maps ids to files

```
<resources>
  <resource identifier="..." type="..." href="...">   ← href is sometimes missing
    <file href="..."/>                                 ← one or more
    <dependency identifierref="..."/>                  ← optional
```

The `identifier` values in `<organizations>` are the same ones used in `module_meta.xml`.

---

## Gotchas

- **`identifierref` points to different things depending on where it is:**
  - inside `<item>` → a `<resource>` in `imsmanifest.xml`
  - inside `<prerequisite>` → a **module**
  - inside `<completionRequirement>` → an **item**
- **Naming:** `completionRequirements` / `completionRequirement` are camelCase. Every other tag uses underscores.
- **Namespaces:** every tag is namespaced, and the two files use different namespaces:
  - `module_meta.xml`: `http://canvas.instructure.com/xsd/cccv1p0`
  - `imsmanifest.xml`: `http://www.imsglobal.org/xsd/imsccv1p1/imscp_v1p1`
- **Optional tags:** many tags appear only when they have a value, so a missing tag is normal. Don't treat it as an error.
