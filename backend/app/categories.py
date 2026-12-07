"""Category tree rules: depth limit, unique names, and moves without cycles.

The tree is small, so each check loads every Category once and works in memory.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import MAX_CATEGORY_DEPTH, Category
from .services import conflict, invalid


@dataclass
class CategoryTree:
    by_id: dict[int, Category]
    children: dict[int | None, list[Category]]

    @classmethod
    def load(cls, db: Session) -> "CategoryTree":
        categories = db.scalars(select(Category)).all()
        children: dict[int | None, list[Category]] = {}
        for category in categories:
            children.setdefault(category.parent_id, []).append(category)
        for siblings in children.values():
            siblings.sort(key=lambda c: (c.name.lower(), c.id))
        return cls({c.id: c for c in categories}, children)

    def ancestors(self, category_id: int | None) -> list[Category]:
        """The Category itself and its ancestors, from the root down."""
        chain = []
        while category_id is not None:
            category = self.by_id[category_id]
            chain.append(category)
            category_id = category.parent_id
        return chain[::-1]

    def subtree(self, category_id: int) -> list[Category]:
        """The Category and all its descendants, depth first."""
        nodes = [self.by_id[category_id]]
        for child in self.children.get(category_id, []):
            nodes.extend(self.subtree(child.id))
        return nodes

    def height(self, category_id: int) -> int:
        """Levels in the subtree rooted here: 1 for a Category without children."""
        return 1 + max((self.height(c.id) for c in self.children.get(category_id, [])), default=0)

    def ordered(self, parent_id: int | None = None) -> list[Category]:
        """Every Category in tree order: each parent before its children, siblings by name."""
        nodes = []
        for child in self.children.get(parent_id, []):
            nodes.append(child)
            nodes.extend(self.ordered(child.id))
        return nodes


def check_placement(
    tree: CategoryTree,
    *,
    name: str,
    parent_id: int | None,
    category: Category | None = None,
) -> None:
    """Reject a new or changed Category that would break the tree rules.

    `category` is the existing Category being renamed or moved, or None when
    creating one. Raises 422 for an impossible position and 409 for a name clash.
    """
    if parent_id is not None and parent_id not in tree.by_id:
        raise invalid("Parent category does not exist")
    subtree = tree.subtree(category.id) if category else []
    if category and any(node.id == parent_id for node in subtree):
        raise invalid("A category cannot be moved inside itself or its subcategories")

    ancestors = tree.ancestors(parent_id)
    height = tree.height(category.id) if category else 1
    if len(ancestors) + height > MAX_CATEGORY_DEPTH:
        raise invalid(f"Categories can be at most {MAX_CATEGORY_DEPTH} levels deep")

    key = name.lower()
    own_id = category.id if category else None
    if any(
        sibling.name.lower() == key and sibling.id != own_id
        for sibling in tree.children.get(parent_id, [])
    ):
        raise conflict("A category with this name already exists here")

    # Along every branch through this Category, no name may repeat.
    above = {a.name.lower() for a in ancestors}
    below = {node.name.lower() for node in subtree[1:]}
    if key in above or key in below or above & below:
        raise conflict("A category cannot share its name with a parent or subcategory")


def check_removal(tree: CategoryTree, category: Category) -> None:
    """Removing a Category moves its children up a level; reject sibling name clashes."""
    children = tree.children.get(category.id, [])
    staying = {
        c.name.lower(): c.name
        for c in tree.children.get(category.parent_id, [])
        if c.id != category.id
    }
    clashes = [c.name for c in children if c.name.lower() in staying]
    if clashes:
        raise conflict(
            "Its subcategories would move up next to categories with the same name "
            f"({', '.join(clashes)}); rename or move them first"
        )
