from app.models.entities import DiagramType
from app.schemas.uml import UMLDiagramOutput


def render_mermaid(diagram: UMLDiagramOutput) -> str:
    """Render validated structured data to conservative Mermaid text.

    Labels are escaped and never interpreted as executable code. This renderer
    is intentionally small; the structured specification remains the source of truth.
    """
    if diagram.diagram_type is DiagramType.USE_CASE:
        lines = ["flowchart LR"]
        for actor in diagram.actors:
            lines.append(f'    {actor.id}(({_label(actor.name)}))')
        for node in diagram.nodes:
            lines.append(f'    {node.id}[{_label(node.label)}]')
        for relation in diagram.relationships:
            lines.append(f"    {relation.source_id} -->|{_label(relation.label or relation.relationship_type)}| {relation.target_id}")
        return "\n".join(lines)
    if diagram.diagram_type is DiagramType.CLASS:
        lines = ["classDiagram"]
        for item in diagram.classes:
            lines.append(f"    class {item.id} {{")
            for attribute in item.attributes:
                lines.append(f"        {_label(attribute.type)} {_label(attribute.name)}")
            for method in item.methods:
                lines.append(f"        {_label(method.name)}()")
            lines.append("    }")
        for relation in diagram.relationships:
            lines.append(f"    {relation.source_id} --> {relation.target_id}")
        return "\n".join(lines)
    if diagram.diagram_type is DiagramType.SEQUENCE:
        lines = ["sequenceDiagram"]
        for item in diagram.messages:
            lines.append(f"    {item.source_id}->>{item.target_id}: {_label(item.message)}")
        return "\n".join(lines)
    if diagram.diagram_type is DiagramType.ACTIVITY:
        lines = ["flowchart TD"]
        for item in diagram.activities:
            shape = "{" if item.kind == "decision" else "["
            close = "}" if item.kind == "decision" else "]"
            lines.append(f"    {item.id}{shape}{_label(item.name)}{close}")
            for target in item.next_ids:
                lines.append(f"    {item.id} --> {target}")
        return "\n".join(lines)
    if diagram.diagram_type is DiagramType.COMPONENT:
        lines = ["flowchart LR"]
        for item in diagram.components:
            lines.append(f"    {item.id}[{_label(item.name)}]")
        for connection in diagram.connections:
            lines.append(f"    {connection.source_id} -->|{_label(connection.label or connection.protocol or '')}| {connection.target_id}")
        return "\n".join(lines)
    lines = ["flowchart LR"]
    for item in diagram.deployment_nodes:
        lines.append(f"    {item.id}[[{_label(item.name)}]]")
    for connection in diagram.connections:
        lines.append(f"    {connection.source_id} -->|{_label(connection.label or connection.protocol or '')}| {connection.target_id}")
    return "\n".join(lines)


def _label(value: str) -> str:
    return value.replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("[", "(").replace("]", ")").replace("{", "(").replace("}", ")").replace("|", "/")
