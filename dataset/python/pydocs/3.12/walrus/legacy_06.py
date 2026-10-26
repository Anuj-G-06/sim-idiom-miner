if self._is_special:
    ans = self._check_nans(context=context)
    if ans:
        return ans
