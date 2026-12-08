from typing import Literal

# Derived from Canvas documentation

WorkflowState = Literal["active", "unpublished"]

ContentType = Literal[
    "WikiPage",
    "Attachment",
    "Quizzes::Quiz",
    "ContextModuleSubHeader",
    "Assignment",
    "DiscussionTopic",
    "ExternalUrl",
    "ContextExternalTool",
]

CompletionType = Literal[
    "must_view",
    "must_mark_done",
    "must_contribute",
    "must_submit",
    "min_score",
    "min_percentage",
]
