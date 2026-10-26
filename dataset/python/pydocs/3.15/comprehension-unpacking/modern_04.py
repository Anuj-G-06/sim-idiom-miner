# current:
comments = []
for token in self:
    comments.extend(token.comments)
return comments

# proposed:
return [*token.comments for token in self]
