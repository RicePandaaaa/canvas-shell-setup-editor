from dataclasses import dataclass


@dataclass
class Resource:
    """Represents a single <resource> entry from imsmanifest.xml

    Maps an identifier to the file(s) that hold the actual content. A ModuleItem's
    resource_id (its <identifierref>) points to one of these.

    Attributes:
        identifier (str): The id that a ModuleItem's resource_id refers to
        type (str): Resource kind (webcontent, imsqti_xmlv1p2/..., imsbasiclti_xmlv1p0, etc.)
        href (str | None): Main file path relative to the course folder; missing on some types (e.g. quizzes)
    """
    identifier: str
    type: str
    href: str | None = None
