def count_functions_with_annotations(
    file_content: str, file_path: str
) -> Tuple[int, int, int, int, float, List[str], List[dict]]:
    tree = ast.parse(file_content)
    total_functions = 0
    annotated_functions = 0
    functions_with_defaults = 0
    total_annotations = 0
    function_names = []
    modified_functions = []

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            total_functions += 1
            function_names.append(node.name)
            has_annotation = False
            has_default = len(node.args.defaults) > 0
            annotations_count = sum(1 for arg in node.args.args if arg.annotation) + (
                1 if node.returns else 0
            )
            if annotations_count > 0:
                annotated_functions += 1
            total_annotations += annotations_count
            if has_default:
                functions_with_defaults += 1

            # Remove typing information and store the modified function
            modified_node = remove_typing_information(node)
            modified_functions.append(
                {
                    "name": node.name,
                    "modified_function": ast.unparse(modified_node),
                    "path": file_path,
                }
            )

    average_annotations = total_annotations / total_functions if total_functions else 0
    return (
        total_functions,
        annotated_functions,
        functions_with_defaults,
        total_annotations,
        average_annotations,
        function_names,
        modified_functions,
    )


def remove_typing_information(node: ast.FunctionDef) -> ast.FunctionDef:
    for arg in node.args.args:
        arg.annotation = None
    if node.returns:
        node.returns = None
    return node
def analyze_repository(repo_url: str, *, github_token: str) -> dict:
    owner, repo = extract_repo_info(repo_url)
    try:
        repo_details = get_repo_details(owner, repo, github_token=github_token)
        files = get_files_in_directory(
            owner,
            repo,
            max_depth=1,
            github_token=github_token,
        )
        total_files = len(files)
        total_functions = 0
        total_annotated_functions = 0
        total_functions_with_defaults = 0
        total_annotations = 0
