def get_unique_name_list_from_class_list(cls_list):
    all_names = [cls.__name__.lower() for cls in cls_list]
    final_names = []
    for name in all_names:
        occurences = all_names.count(name)
        if occurences == 1:
            final_names.append(name)
        else:
            for i in range(occurences):
                if name + str(i) not in final_names:
                    final_names.append(name + str(i))
                    break
    return final_names
